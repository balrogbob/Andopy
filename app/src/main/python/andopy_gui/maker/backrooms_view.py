"""The backrooms on the screen, for the maker's play mode and its editor: the chunks of a procibattle.backrooms.World
round the player, lit by their own lamps, by a torch, and by what shines in what's wet.

    place = backrooms_view.Place(world)
    each frame: place.update(at)                    # makes the chunks round a place, in a thread, and uploads them
                place.draw(camera, f, t)            # them all
                place.thing(mesh, matrix)           # something that stands in there, in the same light (Place.mesh)
                place.after()                       # marks and glows, over it all; then the renderer's own again

How light it is in the air round the player is one picture of three dimensions that goes round like a clock: every chunk
has its own place in it, and nothing has to be told which lamps are near.
"""
import math
import os
import queue
import threading

import numpy as np

from andopy_gui import procgen, scene, stereo
from andopy_gui.gl import gles as g
from procibattle import backrooms as B
from procibattle.backrooms import surfaces
from procibattle.backrooms.build import FINE

SLOTS = 7                                       # chunks a side of what's kept
SHOW, HOLD = 2, 3                               # they're made this many chunks round the player, and kept this many

_VS = """#version 300 es
precision highp float;
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec2 uv;
layout(location = 3) in vec4 color;
layout(location = 4) in vec2 stuff;
uniform mat4 view, projection, model;
uniform vec3 eye;
#ifdef PARTS
uniform mat4 parts[PARTS];
#endif
out highp vec3 v_world;
out vec3 v_normal;
out highp vec2 v_uv;
out vec4 v_color;
flat out int v_layer;
flat out int v_sort;
void main() {
    v_uv = uv;
    v_color = color;
    v_layer = int(stuff.x + 0.5);
    v_sort = int(stuff.y + 0.5);
#ifdef PARTS
    mat4 m = model * parts[v_sort];
    v_sort = 0;
#else
    mat4 m = model;
#endif
    vec4 w = m * vec4(position, 1.0);
#ifdef SOFT
    if (v_sort >= 2) {                                      // a glow: it turns to whoever looks
        vec3 right = vec3(view[0][0], view[1][0], view[2][0]), up = vec3(view[0][1], view[1][1], view[2][1]);
        w.xyz += (right * normal.x + up * normal.y) * normal.z;
        vec3 to = eye - w.xyz;                              // (and stands out from what it's fixed to)
        w.xyz += to * min(normal.z * 0.7 / max(length(to), 0.01), 0.5);
    }
#endif
    v_world = w.xyz;
    v_normal = mat3(m) * normal;
    gl_Position = projection * view * w;
}
"""

_FS = """#version 300 es
precision highp float;
precision highp sampler2DArray;
precision highp sampler3D;
in highp vec3 v_world;
in vec3 v_normal;
in highp vec2 v_uv;
in vec4 v_color;
flat in int v_layer;
flat in int v_sort;
uniform sampler2DArray shade, relief;
uniform sampler3D air, way;
uniform sampler2D map;
uniform vec3 eye, ambient, fog_color, high, wall_color, tint;
uniform vec4 torch_at, torch_way, beam_at, beam_way;       // w: how far it reaches; how wide it is
uniform vec3 torch_color, beam_color;
uniform float across, fog_far, wink, power, bright, exposure, wet, shine, t, grey, glow;
uniform int steps;
out vec4 frag;

float hash(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}
float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
vec3 at_air(vec3 p) {
    return vec3(p.x / across, p.z / across, (p.y - high.x) / (high.y - high.x));
}
vec3 light_of(vec4 a) {                                     // lamps go out, and come on again
    return max(a.rgb * a.rgb * 4.0 * mix(1.0, wink, a.a) * power, ambient);
}
vec3 mirrored(vec3 p, vec3 r, float rough) {                // what's seen in something wet: a walk over the map
    float far = 0.12, by = 0.24, grow = 1.0 + 2.6 / float(steps);
    vec3 q = p, last = p;
    for (int i = 0; i < steps; i++) {
        q = p + r * far;
        vec4 m = textureLod(map, q.xz / across, 0.0);
        float top = m.a * 8.0;
        if (m.a < 0.06) {
            for (int k = 0; k < 6; k++) {
                vec3 mid = (q + last) * 0.5;
                if (textureLod(map, mid.xz / across, 0.0).a < 0.06) q = mid; else last = mid;
            }
            vec4 a = textureLod(air, at_air(last), 0.0);
            return light_of(a) * wall_color;
        }
        if (q.y > top) {
            q = p + r * ((top - p.y) / max(r.y, 0.01));
            vec4 up = textureLod(map, q.xz / across, 0.0);
            vec4 a = textureLod(air, at_air(q - vec3(0, 0.2, 0)), 0.0);
            return up.rgb * up.rgb * 6.0 * power * mix(1.0, wink, a.a) + light_of(a) * wall_color * 0.4;
        }
        last = q;
        far += by;
        by *= grow;
    }
    return fog_color * power;
}
vec3 spot(vec4 at, vec4 to, vec3 color, vec3 n, vec3 v, float gloss, float hard, out vec3 bounce) {
    vec3 d = at.xyz - v_world;
    float far = length(d);
    d /= max(far, 1e-3);
    float c = dot(-d, to.xyz), edge = to.w;
    float cone = smoothstep(edge, mix(edge, 1.0, 0.55), c) * 0.85 + 0.15 * smoothstep(edge - 0.22, edge, c);
    cone *= 0.82 + 0.18 * sin(acos(clamp(c, -1.0, 1.0)) * 46.0);
    float e = cone * max(1.0 - far / at.w, 0.0) * 14.0 / (4.4 + far * far);
    vec3 h = normalize(d + v);
    bounce = color * e * gloss * pow(max(dot(n, h), 0.0), hard);
    return color * e * max(dot(n, d), 0.0);
}
void main() {
    vec4 pic = texture(shade, vec3(v_uv, float(v_layer)));
    float far = distance(eye, v_world);
#ifdef SOFT
    if (v_sort >= 2) {
        float r = length(v_uv - 0.5) * 2.0, k = max(1.0 - r, 0.0);
        k = k * k * v_color.a * (v_sort == 3 ? wink : 1.0) * power * exp(-far / fog_far) * smoothstep(0.3, 1.6, far);
        frag = vec4(v_color.rgb * k * bright, 0.0);
        return;
    }
    if (pic.a < 0.01) discard;
#else
    if (pic.a < 0.5) discard;
#endif
    vec4 rel = texture(relief, vec3(v_uv, float(v_layer)));
    vec3 n = normalize(v_normal), v = normalize(eye - v_world);
    if (!gl_FrontFacing) n = -n;
    vec3 flat_ = n;
    vec3 px = dFdx(v_world), py = dFdy(v_world);
    vec2 ux = dFdx(v_uv), uy = dFdy(v_uv);
    float det = ux.x * uy.y - uy.x * ux.y;
    if (abs(det) > 1e-14) {
        vec3 T = normalize((px * uy.y - py * ux.y) * sign(det)), Bt = normalize((py * ux.x - px * uy.x) * sign(det));
        vec2 b = (rel.rg * 2.0 - 1.0) * (1.0 / (1.0 + far * 0.06));
        n = normalize(n + (T * b.x + Bt * b.y));
    }
    vec3 c = pow(pic.rgb, vec3(2.2)) * v_color.rgb * tint;
    float rough = rel.b, metal = rel.a, pool = 0.0;
    if (wet > 0.0 && flat_.y > 0.9) {
        float k = noise(v_world.xz * 0.32) * 0.65 + noise(v_world.xz * 0.95 + 7.0) * 0.27
                + noise(v_world.xz * 3.7) * 0.08;
        pool = smoothstep(1.0 - wet, 1.0 - wet + 0.035, k);
        float damp = smoothstep(1.0 - wet - 0.16, 1.0 - wet, k);
        c *= 1.0 - 0.45 * damp;
        rough = mix(rough, 0.03, pool);
        vec2 s = v_world.xz * 2.3 + t * vec2(0.13, 0.09), z = v_world.xz * 5.1 - t * vec2(0.10, 0.16);
        vec2 b = vec2(noise(s) + 0.5 * noise(z), noise(s + 31.7) + 0.5 * noise(z + 17.3)) - 0.75;
        n = normalize(mix(n, vec3(b.x * 0.035, 1.0, b.y * 0.035), pool));
    }
    vec3 q = at_air(v_world + flat_ * 0.16);
    vec4 a = texture(air, q), w = texture(way, q);
    vec3 from = w.xyz * 2.0 - 1.0, L = light_of(a);
    vec3 e = L * max(0.34 + 0.86 * dot(from, n), 0.04);
    e *= mix(0.62, 1.0, smoothstep(0.30, 0.95, w.a));
    float gloss = (1.0 - rough) * (1.0 - rough);
    vec3 f0 = mix(vec3(0.04), c, metal), diffuse = c * (1.0 - metal * 0.8);
    float side = pow(1.0 - max(dot(n, v), 0.0), 5.0);
    vec3 fres = f0 + (1.0 - f0) * side * gloss;
    vec3 rgb = diffuse * e;
    float hard = mix(6.0, 90.0, gloss);
    vec3 l = normalize(from + vec3(0, 1e-3, 0));
    rgb += L * (f0 * 2.2 + 0.05 * gloss) * pow(max(dot(n, normalize(l + v)), 0.0), hard)
            * (0.4 + 3.0 * gloss) * length(from);
    rgb += L * f0 * metal * 0.5;
    if (steps > 0 && gloss > 0.25) {
        vec3 r = reflect(-v, normalize(mix(flat_, n, pool > 0.0 ? 1.0 : 0.35)));
        float k = pool > 0.0 ? pool : shine * gloss;
        rgb = mix(rgb, mirrored(v_world + flat_ * 0.05, r, rough), clamp(fres * k * 1.4 + 0.05 * k, 0.0, 1.0));
    }
    vec3 shine_, more;
    if (torch_at.w > 0.0) {
        more = spot(torch_at, torch_way, torch_color, n, v, 0.04 + gloss * 0.9 + metal * 0.3, hard, shine_);
        rgb += diffuse * more + shine_ * (0.3 + fres);
    }
    if (beam_at.w > 0.0) {
        more = spot(beam_at, beam_way, beam_color, n, v, gloss, hard, shine_);
        rgb += diffuse * more + shine_ * fres;
    }
    rgb += c * v_color.a * (v_sort == 1 ? wink : 1.0) * power;
    rgb += c * glow;
    float fog = 1.0 - exp(-pow(far / fog_far * 1.35, 2.2));
    vec3 mist = fog_color * (0.25 + 0.75 * power);
    rgb = mix(rgb, mist, fog);
    rgb = max(rgb * exposure, 0.0);
    rgb = rgb * (2.51 * rgb + 0.03) / (rgb * (2.43 * rgb + 0.59) + 0.14);
    rgb = mix(rgb, vec3(dot(rgb, vec3(0.3, 0.6, 0.1))) * vec3(0.92, 0.96, 1.0), grey);
    rgb = pow(clamp(rgb, 0.0, 1.0), vec3(1.0 / 2.2)) * bright;
#ifdef SOFT
    frag = vec4(rgb * pic.a, pic.a);
#else
    frag = vec4(rgb, 1.0);
#endif
}
"""


def _array(pictures):
    t = int(g.glGenTextures(1))
    n, h, w = pictures.shape[:3]
    g.glBindTexture(g.GL_TEXTURE_2D_ARRAY, t)
    g.glTexImage3D(g.GL_TEXTURE_2D_ARRAY, 0, g.GL_RGBA8, w, h, n, 0, g.GL_RGBA, g.GL_UNSIGNED_BYTE,
                   np.ascontiguousarray(pictures))
    g.glGenerateMipmap(g.GL_TEXTURE_2D_ARRAY)
    for k, v in ((g.GL_TEXTURE_MIN_FILTER, g.GL_LINEAR_MIPMAP_LINEAR), (g.GL_TEXTURE_MAG_FILTER, g.GL_LINEAR),
                 (g.GL_TEXTURE_WRAP_S, g.GL_REPEAT), (g.GL_TEXTURE_WRAP_T, g.GL_REPEAT)):
        g.glTexParameteri(g.GL_TEXTURE_2D_ARRAY, k, v)
    return t


def _volume(size, slices):
    t = int(g.glGenTextures(1))
    g.glBindTexture(g.GL_TEXTURE_3D, t)
    g.glTexImage3D(g.GL_TEXTURE_3D, 0, g.GL_RGBA8, size, size, slices, 0, g.GL_RGBA, g.GL_UNSIGNED_BYTE,
                   np.zeros((slices, size, size, 4), np.uint8))
    for k, v in ((g.GL_TEXTURE_MIN_FILTER, g.GL_LINEAR), (g.GL_TEXTURE_MAG_FILTER, g.GL_LINEAR),
                 (g.GL_TEXTURE_WRAP_S, g.GL_REPEAT), (g.GL_TEXTURE_WRAP_T, g.GL_REPEAT),
                 (g.GL_TEXTURE_WRAP_R, g.GL_CLAMP_TO_EDGE)):
        g.glTexParameteri(g.GL_TEXTURE_3D, k, v)
    return t


def pictures(level, size):
    """A level's pictures, kept between runs, since they take a while to draw."""
    where = os.path.join(procgen.cache_dir() or "", f"backrooms-{level.name}-{size}.npz")
    try:
        with np.load(where) as f:
            if list(f["names"]) == list(level.looks):
                return f["shade"], f["relief"]
    except (OSError, ValueError, KeyError):
        pass
    a, b = surfaces.pictures(level.looks, size)
    try:
        np.savez(where + ".part.npz", names=np.array(level.looks), shade=a, relief=b)
        os.replace(where + ".part.npz", where)
    except OSError:
        pass
    return a, b


def mesh(a):
    """What's drawn of a shape's arrays; None if there's nothing in it."""
    if not len(a["idx"]):
        return None
    m = scene.Mesh(a["pos"], a["nor"], a["uv"], a["col"], a["idx"])
    m.attribute(4, a["mat"], 2)
    return m


class _Maker(threading.Thread):
    """Builds chunks beside the game."""

    def __init__(self):
        super().__init__(daemon=True)
        self.todo, self.done, self.wanted, self.now = queue.Queue(), queue.Queue(), set(), None
        self.start()

    def run(self):
        while True:
            job = self.todo.get()
            if job is None:
                return
            key, world, chunk = job
            if key not in self.wanted:
                continue
            try:
                got = B.build(world, *chunk)
                got["map"] = _map(world, *chunk)
            except Exception as e:                      # (told to whoever draws, who's where it can be seen)
                got = e
            self.done.put((key, got))


def _map(world, cx, cz):
    """What a wet floor sees from below: (64, 64, 4): how the ceiling shines (the root of it), and how high it is over
    8 m; 0 where there's wall."""
    p = world.plan(cx, cz)
    n = B.N * FINE
    out = np.zeros((n, n, 4), np.float32)
    up = lambda a: np.repeat(np.repeat(a, FINE, 0), FINE, 1).T
    out[..., 3] = np.where(up(p.what) == 1, 0.0, up(p.top) / 8.0)
    fine = world.cell / FINE
    for x, z, wide, deep, r, gr, b in p.data.get("shines", ()):
        x0, z0 = int(round(x / fine)), int(round(z / fine))
        x1, z1 = max(x0 + 1, int(round((x + wide) / fine))), max(z0 + 1, int(round((z + deep) / fine)))
        out[z0:z1, x0:x1, :3] = np.sqrt(np.clip(np.array((r, gr, b)) / 6.0, 0, 1))
    return (np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)


class Place:
    """See the module's doc."""

    shaders = {}
    # (less: the eyes are shut; fear; lamps that flicker; all of them)
    bright, grey, wink, power = 1.0, 0.0, 1.0, 1.0

    def __init__(self, world, detail=1.0):
        self.world, self.level = world, world.level
        self.detail = detail
        self.shade, self.relief = (_array(a) for a in pictures(self.level, 512 if detail > 0.6 else 256))
        self.points = SLOTS * B.N * FINE
        self.air, self.way = (_volume(self.points, self.level.slices) for _ in "ab")
        self.map = int(g.glGenTextures(1))
        g.glBindTexture(g.GL_TEXTURE_2D, self.map)
        g.glTexImage2D(g.GL_TEXTURE_2D, 0, g.GL_RGBA8, self.points, self.points, 0, g.GL_RGBA, g.GL_UNSIGNED_BYTE,
                       np.zeros((self.points, self.points, 4), np.uint8))
        for k, v in ((g.GL_TEXTURE_MIN_FILTER, g.GL_NEAREST), (g.GL_TEXTURE_MAG_FILTER, g.GL_NEAREST),
                     (g.GL_TEXTURE_WRAP_S, g.GL_REPEAT), (g.GL_TEXTURE_WRAP_T, g.GL_REPEAT)):
            g.glTexParameteri(g.GL_TEXTURE_2D, k, v)
        self.chunks, self.own, self.maker = {}, [], _Maker()
        self.again = set()                              # chunks to build again, although they're there
        self.torch = self.beam = None                   # (where, which way, colour, how far, the cosine of how wide)
        self.r, self.drawn = None, 0

    def delete(self):
        self.maker.wanted = set()
        self.maker.todo.put(None)
        for c in self.chunks.values():
            for m in c["meshes"]:
                if m is not None:
                    m.delete()
        for m in self.own:
            m.delete()
        self.chunks, self.own = {}, []
        g.glDeleteTextures(5, [self.shade, self.relief, self.air, self.way, self.map])

    def shape(self):
        """A shape for something of this level's looks (procibattle.backrooms.Shape)."""
        return B.Shape(self.level.index)

    def mesh(self, shape):
        """A mesh of a shape, kept until this place goes."""
        m = mesh(shape.arrays())
        self.own.append(m)
        return m

    # -- chunks -------------------------------------------------------------------------------------------------------
    def rebuild(self, at):
        """A chunk has changed (its lamps came on): it's made again, and stays as it was until it's ready."""
        if at in self.chunks:
            self.again.add(at)

    @property
    def shown(self):
        return set(self.chunks)

    def update(self, x, z, wait=1, uploads=1):
        """Sees to the chunks round a place. wait: those nearer than this many chunks are waited for."""
        here = self.world.at(x, z)
        far = lambda c: max(abs(c[0] - here[0]), abs(c[1] - here[1]))
        for c in [c for c in self.chunks if far(c) > HOLD or c not in self.world.recipes]:
            for m in self.chunks.pop(c)["meshes"]:
                if m is not None:
                    m.delete()
        about = ((here[0] + i, here[1] + j) for i in range(-SHOW, SHOW + 1) for j in range(-SHOW, SHOW + 1))
        need = sorted((c for c in about if c in self.world.recipes and (c not in self.chunks or c in self.again)),
                      key=lambda c: (far(c), c))
        keys = {(c, self.world.version.get(c)): c for c in need}
        for key in keys:
            if key not in self.maker.wanted:
                self.maker.wanted.add(key)
                self.maker.todo.put((key, self.world, key[0]))
        n = 0
        while True:
            urgent = any(far(c) < wait and c not in self.chunks for c in need)
            try:
                key, got = self.maker.done.get(timeout=20.0) if urgent else self.maker.done.get_nowait()
            except queue.Empty:
                return
            if isinstance(got, Exception):
                raise got
            self.maker.wanted.discard(key)
            self.again.discard(key[0])
            if key[1] == self.world.version.get(key[0]) and far(key[0]) <= HOLD:
                self._put(key[0], got)
                n += 1
            if n >= uploads and not urgent:
                return

    def ready(self, x, z, far=SHOW):
        """Whether all the chunks this near a place can be seen by now."""
        a, b = self.world.at(x, z)
        return all((a + i, b + j) in self.chunks for i in range(-far, far + 1) for j in range(-far, far + 1)
                   if (a + i, b + j) in self.world.recipes)

    def _put(self, at, b):
        old = self.chunks.pop(at, None)
        for m in old["meshes"] if old else ():
            if m is not None:
                m.delete()
        n = B.N * FINE
        x, z = at[0] % SLOTS * n, at[1] % SLOTS * n
        g.glPixelStorei(g.GL_UNPACK_ALIGNMENT, 4)
        for tex, a in zip((self.air, self.way), b["light"]):
            g.glBindTexture(g.GL_TEXTURE_3D, tex)
            g.glTexSubImage3D(g.GL_TEXTURE_3D, 0, x, z, 0, n, n, a.shape[0], g.GL_RGBA, g.GL_UNSIGNED_BYTE,
                              np.ascontiguousarray(a))
        g.glBindTexture(g.GL_TEXTURE_2D, self.map)
        g.glTexSubImage2D(g.GL_TEXTURE_2D, 0, x, z, n, n, g.GL_RGBA, g.GL_UNSIGNED_BYTE, np.ascontiguousarray(b["map"]))
        s = B.N * self.world.cell
        meshes = [mesh(b["hard"]), mesh(b["soft"])]
        lo, hi = (np.array(q, float) for q in (meshes[0] or meshes[1]).bounds)
        corner = np.array((at[0] * s, 0.0, at[1] * s))
        self.chunks[at] = {"meshes": meshes, "corner": corner,
                           "middle": corner + (lo + hi) / 2, "half": (hi - lo) / 2 + 0.3}

    # -- drawing ------------------------------------------------------------------------------------------------------
    def shader(self, *how):
        if how not in Place.shaders:
            put = "".join(f"#define {h}\n" for h in how)
            vs, fs = (s.replace("#version 300 es\n", "#version 300 es\n" + put) for s in (_VS, _FS))
            Place.shaders[how] = scene.Shader(vs, fs)
        return Place.shaders[how]

    def _use(self, *how):
        s, r, L = self.shader(*how).use(), self.r, self.level
        cam = r.camera
        for k, v in (
            ("view", cam.view_matrix()),
            ("projection", cam.projection_matrix(r.aspect)),
            ("eye", cam.position),
            ("ambient", tuple(q * self.world.tune["light"] for q in L.ambient)),
            ("fog_color", L.fog),
            ("fog_far", L.fog_far),
            ("high", (L.deep, L.tall, 0.0)),
            ("wall_color", self.wall_color),
            ("across", SLOTS * B.N * self.world.cell),
            ("wink", self.wink),
            ("power", self.power),
            ("bright", self.bright),
            ("grey", self.grey),
            ("exposure", L.exposure),
            ("wet", L.wet),
            ("shine", L.shine),
            ("t", self.t),
            ("glow", 0.0),
                ("tint", (1.0, 1.0, 1.0))):
            s.set(k, v)
        s.set("steps", (0 if L.wet + L.shine <= 0 else 26 if self.detail > 0.6 else 16))
        for name, lamp in (("torch", self.torch), ("beam", self.beam)):
            at, way, colour, reach, wide = lamp or ((0, 0, 0), (0, -1, 0), (0, 0, 0), 0.0, 0.9)
            s.set(name + "_at", (*(float(q) for q in at), float(reach)))
            s.set(name + "_way", (*(float(q) for q in way), float(wide)))
            s.set(name + "_color", tuple(float(q) for q in colour))
        for i, (k, kind, tex) in enumerate((("shade", g.GL_TEXTURE_2D_ARRAY, self.shade),
                                            ("relief", g.GL_TEXTURE_2D_ARRAY, self.relief),
                                            ("air", g.GL_TEXTURE_3D, self.air), ("way", g.GL_TEXTURE_3D, self.way),
                                            ("map", g.GL_TEXTURE_2D, self.map))):
            g.glActiveTexture(g.GL_TEXTURE0 + 1 + i)
            g.glBindTexture(kind, tex)
            s.set(k, 1 + i)
        g.glActiveTexture(g.GL_TEXTURE0)
        return s

    @property
    def wall_color(self):
        """What its walls look like from afar: for what's mirrored."""
        if "_wall" not in self.__dict__:
            look = next(b[2] for b in self.level.bands if b[1] is None)
            self._wall = tuple(float(q) for q in np.power(
                surfaces.picture(look, 64)[0][..., :3] / 255.0, 2.2).mean((0, 1)))
        return self._wall

    def _seen(self):
        cam, r = self.r.camera, self.r
        clip = stereo.wide(np.asarray(cam.projection_matrix(r.aspect), float)) @ np.asarray(cam.view_matrix(), float)
        sides = np.concatenate([clip[3] + clip[:3], clip[3] - clip[:3]])
        eye = np.asarray(cam.position, float)
        out = []
        for at, c in self.chunks.items():
            if (sides[:, :3] @ c["middle"] + sides[:, 3] + np.abs(sides[:, :3]) @ c["half"] > 0).all():
                out.append((float(np.linalg.norm((c["middle"] - eye)[[0, 2]])), at, c))
        return [c for _, _, c in sorted(out, key=lambda q: q[0])]

    def draw(self, camera, f, t=0.0):
        """All that stands still and is solid, by a camera; leaves the renderer (self.r) begun."""
        self.r, self.t = procgen.renderer(), t
        self.r.begin(camera, f)
        k = 0.25 + 0.75 * self.power
        c = np.maximum(np.array(self.level.fog) * k * self.level.exposure, 0)
        c = (c * (2.51 * c + 0.03) / (c * (2.43 * c + 0.59) + 0.14)).clip(0, 1) ** (1 / 2.2) * self.bright
        scene.clear((*(float(q) for q in c), 1.0))
        g.glEnable(g.GL_DEPTH_TEST)
        g.glDisable(g.GL_BLEND)
        g.glDisable(g.GL_CULL_FACE)
        s = self._use()
        self.seen = self._seen()
        self.drawn = 0
        for c in self.seen:
            if c["meshes"][0] is not None:
                s.set("model", scene.translate(*c["corner"]))
                c["meshes"][0].draw()
                self.drawn += 1
        self.how = ()

    def thing(self, mesh, model, parts=None, tint=(1.0, 1.0, 1.0), glow=0.0):
        """Something that stands in there. parts: matrices, for a mesh whose corners are of parts that move."""
        how = () if parts is None else (f"PARTS {len(parts)}", )
        if how != self.how:
            self._use(*how)
            self.how = how
        s = self.shader(*how)
        s.set("model", np.asarray(model, np.float32))
        s.set("tint", tuple(float(q) for q in tint))
        s.set("glow", float(glow))
        for i, m in enumerate(parts if parts is not None else ()):
            s.set(f"parts[{i}]", np.asarray(m, np.float32))
        mesh.draw()
        self.drawn += 1

    def after(self):
        """What's laid over it all: marks on the walls and the glow about the lamps."""
        g.glEnable(g.GL_BLEND)
        g.glBlendFunc(g.GL_ONE, g.GL_ONE_MINUS_SRC_ALPHA)
        g.glDepthMask(False)
        s = self._use("SOFT")
        for c in reversed(self.seen):
            if c["meshes"][1] is not None:
                s.set("model", scene.translate(*c["corner"]))
                c["meshes"][1].draw()
                self.drawn += 1
        g.glDepthMask(True)
        g.glBlendFunc(g.GL_SRC_ALPHA, g.GL_ONE_MINUS_SRC_ALPHA)
        self.how = None
        self.r.resume()


def flicker(t, seed=0):
    """How bright a lamp is that can't make up its mind: 0 to 1."""
    a = math.sin(t * 9.1 + seed) + math.sin(t * 23.7 + seed * 2.3) + math.sin(t * 3.3 + seed * 5.1)
    return 1.0 if a > -0.4 else 0.12 if a < -1.1 else 0.55
