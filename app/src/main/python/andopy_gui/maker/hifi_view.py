"""Draws procibattle.hifi's models: metal, paint, glass, cloth and rock as they are in the light of a sun, a sky and
lamps, with the sun's shadows and, on or near a planet, its air (planet_view's).

    view = hifi_view.View()                              # one for the program (detail: 0 to 1)
    ship = hifi_view.Thing(solid.arrays())               # a model on the GPU
    view.begin(look, planet=land, sky=(0.3, 0.4, 0.6))   # look: a planet_view.Look; the eye's at (0, 0, 0)
    view.lamps([((x, y, z), (r, g, b), reach), ...])
    view.shadows([(ship, matrix), ...], middle, radius)  # what throws shadows, and round where they're wanted
    view.draw([(ship, matrix), ...], near, far)          # solid things, then what's glass

Matrices are 4x4, from the model to the chart's axes about the eye. A Thing with bones (arrays with "bones" and
"weights") is drawn as (thing, matrix, pose), a pose being (n, 3, 4) matrices.
"""
import numpy as np

from andopy_gui import scene
from andopy_gui.gl import gles as g
from andopy_gui.maker import planet_view
from procibattle.hifi import surfaces

LAMPS, BONES = 16, 40

_VS = """#version 300 es
precision highp float;
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec2 uv;
layout(location = 3) in vec4 color;
layout(location = 4) in vec2 made;                       // its material, and how it glows
#ifdef SKIN
layout(location = 5) in vec4 bones;
layout(location = 6) in vec4 weights;
uniform vec4 pose[%d];
#endif
uniform mat4 view, projection, model;
out vec3 v_at, v_normal;
out vec2 v_uv;
out vec4 v_color;
flat out vec2 v_made;
void main() {
    vec4 p = vec4(position, 1.0);
    vec3 n = normal;
#ifdef SKIN
    vec4 a = vec4(0.0), b = vec4(0.0), c = vec4(0.0);
    for (int i = 0; i < 4; i++) {
        int k = int(bones[i] + 0.5) * 3;
        a += pose[k] * weights[i]; b += pose[k + 1] * weights[i]; c += pose[k + 2] * weights[i];
    }
    n = vec3(dot(a.xyz, n), dot(b.xyz, n), dot(c.xyz, n));
    p = vec4(dot(a, p), dot(b, p), dot(c, p), 1.0);
#endif
    v_at = (model * p).xyz;
    v_normal = mat3(model) * n;
    v_uv = uv;
    v_color = color;
    v_made = made;
    gl_Position = projection * view * vec4(v_at, 1.0);
}
""" % (BONES * 3)

_FS = """#version 300 es
precision highp float;
precision highp sampler2D;
precision mediump sampler2DArray;
in vec3 v_at, v_normal;
in vec2 v_uv;
in vec4 v_color;
flat in vec2 v_made;
uniform sampler2DArray shade, relief;
uniform float tile[TILES];
uniform float outside;                                   // how much of the sun and the sky gets here
uniform vec3 above, below;                               // the light from the sky, and from the ground
uniform vec4 lamp_at[LAMPS];                             // and how far each reaches
uniform vec3 lamp[LAMPS];
uniform int lamps;
uniform vec3 paint;                                      // tints it all
uniform vec4 burn;                                       // a glow over all of it (a hit, a shield, heat)
uniform float seeing;                                    // through it: 1 is solid
uniform float lit;                                       // its own lights: 1, or 0 when they're out
uniform float macro;                                     // big plates over the small (metres), or 0
out vec4 frag;
""" + planet_view._AIR + planet_view._SHADE + """
vec3 around(vec3 d, float rough) {                       // what's mirrored from a way
    vec3 up = normalize(-middle);
    float h = dot(d, up);
    vec3 c = mix(below, above, smoothstep(-0.25 - rough, 0.25 + rough, h));
    float edge = exp(-abs(h) * mix(9.0, 2.0, rough));
    c += (above + below) * 0.35 * edge;
    float bars = smoothstep(0.55, 0.75, sin(d.x * 5.0 + d.z * 3.0 + 1.0) * cos(d.y * 4.0 - d.z * 2.0));
    return c * (1.0 + (1.0 - rough) * (0.9 * bars - 0.25));
}
vec3 shine(vec3 n, vec3 to, vec3 l, vec3 f0, vec3 body, float rough, vec3 light) {
    float nl = dot(n, l);
    if (nl <= 0.0) return vec3(0.0);
    vec3 h = normalize(l + to);
    float nh = max(dot(n, h), 0.0), nv = max(dot(n, to), 0.03), a = rough * rough, a2 = a * a;
    float d = nh * nh * (a2 - 1.0) + 1.0;
    float k = (rough + 1.0) * (rough + 1.0) / 8.0;
    float vis = 0.25 / ((nl * (1.0 - k) + k) * (nv * (1.0 - k) + k));
    vec3 f = f0 + (1.0 - f0) * pow(1.0 - max(dot(h, to), 0.0), 5.0);
    return light * nl * (body * (1.0 - f) + f * min(a2 / (d * d + 1e-5), 60.0) * vis * 0.32);
}
void main() {
    float far = length(v_at);
    vec3 to = -v_at / far, n = normalize(v_normal);
    if (!gl_FrontFacing) n = -n;
    int m = int(v_made.x + 0.5);
    vec3 at = vec3(v_uv / tile[m], float(m));
    vec4 s = texture(shade, at), r = texture(relief, at);
    vec3 px = dFdx(v_at), py = dFdy(v_at);               // the bumps: from how the picture lies on it
    vec2 ux = dFdx(v_uv), uy = dFdy(v_uv);
    vec3 e = cross(py, n), f = cross(n, px);
    vec3 t = e * ux.x + f * uy.x, b = e * ux.y + f * uy.y;
    float big = max(dot(t, t), dot(b, b));
    if (big > 0.0) {
        vec2 q = r.xy * 2.0 - 1.0;
        n = normalize(n + (t * q.x + b * q.y) * inversesqrt(big));
    }
    vec3 base = linear(clamp(v_color.rgb * paint, 0.0, 1.0)) * linear(s.rgb);
    if (macro > 0.0 && (m == PAINT || m == PLATING || m == METAL)) {
        vec3 q = vec3(v_uv / macro, float(PLATING));
        vec4 big_ = texture(shade, q), lie = texture(relief, q);
        base *= mix(1.0, big_.r * 1.35, 0.55);
        n = normalize(n + (t * (lie.x * 2.0 - 1.0) + b * (lie.y * 2.0 - 1.0)) * inversesqrt(max(big, 1e-30)) * 0.5);
    }
    float rough = clamp(r.z, 0.05, 1.0), metal = r.w * 0.72, open_ = v_color.a, a = 1.0;
    vec3 glow = linear(v_color.rgb) * max(v_made.y, 0.0) * linear(s.rgb) * 2.0;
    if (m == WINDOWS) {                                  // the lit ones are bright in the picture
        float on = smoothstep(0.47, 0.6, s.r);
        glow = vec3(1.0, 0.80, 0.52) * on * s.r * (1.1 + v_made.y) ;
        base *= 1.0 - on;
    }
    vec3 f0 = mix(vec3(0.04), base, metal), body = base * (1.0 - metal);
    vec3 light = sun_at(v_at) * 1.25 * outside * in_sun(v_at, normalize(v_normal)) * clamp(open_ * 6.0 - 0.3, 0.0, 1.0);
    vec3 c = shine(n, to, sun, f0, body, rough, light);
    vec3 up = normalize(-middle);
    c += body * mix(below, above, dot(n, up) * 0.5 + 0.5) * open_;
    float nv = max(dot(n, to), 0.0);
    vec3 fr = f0 + (max(vec3(1.0 - rough), f0) - f0) * pow(1.0 - nv, 5.0);
    c += fr * around(reflect(-to, n), rough) * open_;
    for (int i = 0; i < lamps; i++) {
        vec3 l = lamp_at[i].xyz - v_at;
        float d = length(l), k = clamp(1.0 - d / lamp_at[i].w, 0.0, 1.0);
        if (k > 0.0) c += shine(n, to, l / d, f0, body, rough, lamp[i] * k * k / (0.35 + 2.4 * d * d / (lamp_at[i].w
            * lamp_at[i].w) * 4.0)) * (0.35 + 0.65 * open_);
    }
    c += glow * (m == WINDOWS ? 1.0 : lit);
    if (m == GLASS) {
        a = clamp(0.28 + 0.72 * pow(1.0 - nv, 3.0) + dot(c, vec3(0.2)), 0.0, 1.0);
        if (v_made.y > 0.0) a = max(a, 0.75);
        if (v_made.y < -1.5) {                           // a screen: what's outside, by its cameras
            float line = 0.5 + 0.5 * sin(v_uv.y * 700.0) * clamp(1.0 - far * 0.12, 0.0, 1.0);
            c = vec3(0.10, 0.16, 0.20);
            a = 0.10 + 0.10 * line;
        } else if (v_made.y < -0.5) a *= 0.16;           // a clear window
        else if (!gl_FrontFacing) a = 0.05 + 0.12 * pow(1.0 - nv, 3.0);  // a canopy, from in it
    }
    c = mix(c, burn.rgb, burn.a * (0.35 + 0.65 * pow(1.0 - nv, 2.0)));
    vec3 through;
    vec3 haze = breathe(-to, 0.0, far, through, 5);
    frag = vec4(film(c * through + haze * outside), a * seeing);
}
"""

_DARK_FS = """#version 300 es
precision mediump float;
void main() { }
"""


def _defined(source, skin=False):
    m = surfaces.INDEX
    head = "".join(f"#define {k} {v}\n" for k, v in (("TILES", len(surfaces.NAMES)), ("LAMPS", LAMPS),
                                                     ("WINDOWS", m["windows"]),
                                                     ("GLASS", m["glass"]), ("PAINT", m["paint"]),
                                                     ("PLATING", m["plating"]), ("METAL", m["metal"])))
    first, rest = source.split("\n", 1)
    return first + "\n" + head + ("#define SKIN\n" if skin else "") + rest


class Thing:
    """A model on the GPU, from a geo.Solid's arrays()."""

    def __init__(self, arrays):
        a = arrays
        self.vao, self.buffers = g.glGenVertexArrays(1), []
        g.glBindVertexArray(self.vao)
        for loc, name, n in ((0, "pos", 3), (1, "nor", 3), (2, "uv", 2), (3, "col", 4), (4, "mat", 2),
                             (5, "bones", 4), (6, "weights", 4)):
            if name in a:
                self._buffer(g.GL_ARRAY_BUFFER, np.ascontiguousarray(a[name], np.float32))
                g.glEnableVertexAttribArray(loc)
                g.glVertexAttribPointer(loc, n, g.GL_FLOAT, g.GL_FALSE, 0, 0)
        idx = a["idx"]
        clear = (a["mat"][idx[:, 0], 0] == surfaces.INDEX["glass"]) if len(idx) else np.zeros(0, bool)
        self.solid, self.clear = int((~clear).sum()) * 3, int(clear.sum()) * 3
        idx = np.concatenate([idx[~clear], idx[clear]])
        self._buffer(g.GL_ELEMENT_ARRAY_BUFFER, np.ascontiguousarray(idx, np.uint32))
        g.glBindVertexArray(0)
        self.skin = "bones" in a
        lo, hi = (a["pos"].min(0), a["pos"].max(0)) if len(a["pos"]) else (np.zeros(3), np.zeros(3))
        self.middle, self.radius = (lo + hi) / 2, float(np.linalg.norm(hi - lo)) / 2
        self.half, self.fills = (hi - lo) / 2, 1.0       # how far it goes each way; how many times that an ellipsoid
        if len(a["pos"]):                                # has to go to have nearly all of it inside
            some = (a["pos"][::max(1, len(a["pos"]) // 3000)] - self.middle) / np.maximum(self.half, 1e-3)
            self.fills = float(np.quantile(np.linalg.norm(some, axis=1), 0.97))
        self.triangles = len(idx)

    of = None                                            # what it was made from, if whoever made it keeps that

    @property
    def corners(self):
        """(corners, triangles), for what has to know its shape; none if nobody's kept them."""
        a = getattr(self.of, "a", self.of)
        return (a["pos"], a["idx"]) if a is not None else (np.zeros((0, 3), np.float32), np.zeros((0, 3), np.uint32))

    def _buffer(self, kind, data):
        b = g.glGenBuffers(1)
        g.glBindBuffer(kind, b)
        g.glBufferData(kind, data, g.GL_STATIC_DRAW)
        self.buffers.append(b)

    def draw(self, clear=False):
        n, first = (self.clear, self.solid) if clear else (self.solid, 0)
        if n:
            g.glBindVertexArray(self.vao)
            g.glDrawElements(g.GL_TRIANGLES, n, g.GL_UNSIGNED_INT, first * 4)

    def delete(self):
        g.glDeleteBuffers(self.buffers)
        g.glDeleteVertexArrays([self.vao])


def _array(pictures):
    n, h, w = pictures.shape[:3]
    t = g.glGenTextures(1)
    g.glBindTexture(g.GL_TEXTURE_2D_ARRAY, t)
    g.glTexImage3D(g.GL_TEXTURE_2D_ARRAY, 0, g.GL_RGBA8, w, h, n, 0, g.GL_RGBA, g.GL_UNSIGNED_BYTE,
                   np.ascontiguousarray(pictures))
    g.glGenerateMipmap(g.GL_TEXTURE_2D_ARRAY)
    g.glTexParameteri(g.GL_TEXTURE_2D_ARRAY, g.GL_TEXTURE_MIN_FILTER, g.GL_LINEAR_MIPMAP_LINEAR)
    g.glTexParameteri(g.GL_TEXTURE_2D_ARRAY, g.GL_TEXTURE_MAG_FILTER, g.GL_LINEAR)
    return t


_OWN = {"paint", "burn", "seeing", "macro", "lit", "cast", "lights"}            # what a thing may have of its own


def _row(s, name, put, rows):
    """A whole array of a shader's, at once."""
    u = s.uniforms.get(name)
    if u is not None:
        rows = np.ascontiguousarray(rows, np.float32)
        put(u[0], len(rows), rows)


class View:
    """See the module doc."""

    def __init__(self, detail=1.0):
        self.size = 512 if detail > 0.8 else 256
        self.map = 2048 if detail > 0.5 else 1024
        self.shaders, self.arrays, self.fbo = {}, None, None
        self.look, self.planet, self.dark, self.shade_at = None, None, False, np.eye(4)
        self.wide_at = None
        self.lights, self.counted = [], 0
        self._told = {}                                  # {a shader: what it has been told that's for the whole frame}
        self._sides = None                               # and the look's sides, once they're asked for

    def _shader(self, skin, dark=False):
        k = skin, dark
        if k not in self.shaders:
            self.shaders[k] = scene.Shader(_defined(_VS, skin), _DARK_FS if dark else _defined(_FS))
        return self.shaders[k].use()

    # ------------------------------------------------------------------ a frame
    def begin(self, look, planet=None, sky=(0.20, 0.215, 0.25), ground=(0.085, 0.09, 0.11), outside=1.0):
        """planet: the PlanetView one's near (its air and daylight are used, and `sky` and `ground` left alone), or
        None. outside: how much of the sun gets in here."""
        self.look, self.planet, self.dark, self.lights, self.counted = look, planet, False, [], 0
        self._told, self._sides = {}, None
        self.sky, self.ground, self.outside = np.asarray(sky, float), np.asarray(ground, float), outside
        if planet is not None and outside > 0:
            _, blue = planet.daylight(look)
            thick = 1.0 if planet.thin else 0.25
            self.sky = np.maximum(self.sky, blue * 2.6 * thick)
            self.ground = np.maximum(self.ground, blue * 1.15 * thick)

    def lamps(self, lamps):
        """[(place, colour, reach)], from the eye: the sixteen that matter most are used."""
        def much(q):
            return -max(q[1]) * q[2] / (1.0 + float(np.linalg.norm(q[0])))
        self.lights = sorted(lamps, key=much)[:LAMPS]

    def shadows(self, things, middle, radius, wide=None, big=()):
        """Draws the sun's shadow map of the things, for `radius` metres round a place, and one with less in it of the
        big ones for `wide` metres round. ("cast" among a thing's own paint is the pose its shadow has, if that's
        another.)"""
        if self.fbo is None:
            self.fbo, self.depth = g.glGenFramebuffers(1), g.glGenTextures(1)
            g.glBindTexture(g.GL_TEXTURE_2D, self.depth)
            g.glTexImage2D(g.GL_TEXTURE_2D, 0, g.GL_DEPTH_COMPONENT24, self.map * 2, self.map, 0, g.GL_DEPTH_COMPONENT,
                           g.GL_UNSIGNED_INT, None)
            for k, v in ((g.GL_TEXTURE_MIN_FILTER, g.GL_NEAREST), (g.GL_TEXTURE_MAG_FILTER, g.GL_NEAREST),
                         (g.GL_TEXTURE_WRAP_S, g.GL_CLAMP_TO_EDGE), (g.GL_TEXTURE_WRAP_T, g.GL_CLAMP_TO_EDGE)):
                g.glTexParameteri(g.GL_TEXTURE_2D, k, v)
        was = g.glGetIntegerv(g.GL_FRAMEBUFFER_BINDING)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, self.fbo)
        g.glFramebufferTexture2D(g.GL_FRAMEBUFFER, g.GL_DEPTH_ATTACHMENT, g.GL_TEXTURE_2D, self.depth, 0)
        g.glEnable(g.GL_DEPTH_TEST)
        g.glDepthMask(True)
        g.glClear(g.GL_DEPTH_BUFFER_BIT)
        g.glDisable(g.GL_CULL_FACE)
        self.shade_at, self.wide_at = self._shade_map(things, middle, radius, 0), None
        if wide:
            self.wide_at = self._shade_map(big, middle, wide, self.map)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, was)
        g.glViewport(*self.look.rect)
        self.dark = True

    def _shade_map(self, things, middle, radius, x):
        sun = self.look.sun
        side = np.cross((0.0, 1.0, 0.0) if abs(sun[1]) < 0.9 else (1.0, 0.0, 0.0), sun)
        side /= np.linalg.norm(side)
        m = np.eye(4)
        m[0, :3], m[1, :3], m[2, :3] = side / radius, np.cross(sun, side) / radius, -np.asarray(sun) / (radius * 3)
        m[:3, 3] = -m[:3, :3] @ np.asarray(middle, float)
        m = m.astype(np.float32)
        g.glViewport(x, 0, self.map, self.map)
        for skin in (False, True):
            some = [t for t in things if t[0].skin == skin]
            if some:
                s = self._shader(skin, True)
                s.set("view", m)
                s.set("projection", np.eye(4, dtype=np.float32))
                for t in some:
                    own = t[-1] if isinstance(t[-1], dict) else {}
                    self._place(s, (*t[:2], own["cast"]) if "cast" in own else t)
                    t[0].draw()
        return m

    def shade(self, s, unit):
        """Gives a shader with planet_view._SHADE in it the shadows, on a texture unit."""
        s.set("shadowy", 1.0 / self.map if self.dark else 0.0)
        s.set("shade_at", self.shade_at)
        s.set("wide", 1.0 if self.wide_at is not None else 0.0)
        if self.wide_at is not None:
            s.set("wide_at", self.wide_at)
        s.set("dark", unit)
        g.glActiveTexture(g.GL_TEXTURE0 + unit)
        g.glBindTexture(g.GL_TEXTURE_2D, self.depth if self.fbo else 0)

    @staticmethod
    def _place(s, t):
        s.set("model", t[1])
        if t[0].skin:
            pose = np.asarray(t[2], np.float32).reshape(-1, 4)
            g.glUniform4fv(s.uniforms["pose"][0], len(pose), pose)

    def _seen(self, t, sides, near, far):
        m = np.asarray(t[1], float)
        p = m[:3, :3] @ t[0].middle + m[:3, 3]
        r = t[0].radius * float(np.linalg.norm(m[:3, 0])) * (1.3 if t[0].skin else 1.0)
        d = float(np.linalg.norm(p))
        return None if d - r > far or d + r < near or (sides @ p < -r).any() else d

    def sees(self, thing, m, near=0.1, far=5000.0):
        """Whether any of a thing may be in view, so that it's worth finding out its lamps."""
        return self._seen((thing, m), self._edges(), near, far) is not None

    def _edges(self):
        if self._sides is None or self._sides[0] is not self.look:
            self._sides = self.look, self.look.sides()
        return self._sides[1]

    def draw(self, things, near=0.1, far=5000.0, paint=(1.0, 1.0, 1.0), burn=(0.0, 0.0, 0.0, 0.0), seeing=1.0):
        """things: [(thing, matrix)] or [(thing, matrix, pose)], and for each its own paint after that if wanted (a
        dict: {"paint": ..., "burn": ..., "seeing": ..., "macro": ..., "lit": ..., "lights": ...} last; its lights are
        instead of the view's)."""
        look, sides = self.look, self._edges()
        seen = [(d, t) for t in things for d in (self._seen(t, sides, near, far),) if d is not None]
        if not seen:
            return 0
        seen.sort(key=lambda q: q[0])
        if self.arrays is None:
            self.arrays = [_array(p) for p in surfaces.pictures(self.size)]
        proj = look.projection(near, far)
        g.glEnable(g.GL_DEPTH_TEST)
        g.glDisable(g.GL_CULL_FACE)
        for clear in (False, True):
            for skin in (False, True):
                some = [t for _, t in (seen[::-1] if clear else seen)
                        if t[0].skin == skin and (t[0].clear if clear else t[0].solid)]
                if not some:
                    continue
                s = self._shader(skin)
                self._common(s, proj, paint, burn, seeing)
                if clear or seeing < 1.0:
                    g.glEnable(g.GL_BLEND)
                    g.glBlendFunc(g.GL_SRC_ALPHA, g.GL_ONE_MINUS_SRC_ALPHA)
                    g.glDepthMask(False)
                usual = dict(paint=paint, burn=burn, seeing=seeing, macro=0.0, lit=1.0)
                for t in some:
                    own = t[-1] if isinstance(t[-1], dict) else None
                    if own:
                        for k, v in own.items():
                            if k == "lights":
                                self._lamps(s, v)
                            elif k != "cast":
                                s.set(k, v)
                    self._place(s, t)
                    t[0].draw(clear)
                    if own:
                        for k in own.keys() & usual.keys():
                            s.set(k, usual[k])
                        if "lights" in own and t is not some[-1]:
                            self._lamps(s, self.lights)
                        if not own.keys() <= _OWN:
                            self._told.pop(s, None)
                g.glDisable(g.GL_BLEND)
                g.glDepthMask(True)
        g.glBindVertexArray(0)
        g.glActiveTexture(g.GL_TEXTURE0)
        self.counted += sum(t[0].triangles for _, t in seen)
        return len(seen)

    def _common(self, s, proj, paint, burn, seeing):
        look = self.look
        now = id(look), id(self.planet), self.dark, self.outside, id(self.sky), id(self.ground), id(self.shade_at), \
            id(self.wide_at)
        if self._told.get(s) != now:                     # (it's told once: there may be a hundred draws in a frame)
            self._told[s] = now
            self._whole_frame(s)
        s.set("view", look.view)
        s.set("projection", proj)
        s.set("paint", paint)
        s.set("burn", burn)
        s.set("seeing", seeing)
        s.set("macro", 0.0)
        s.set("lit", 1.0)
        self._lamps(s, self.lights)
        for unit, (kind, tex, name) in enumerate(((g.GL_TEXTURE_2D_ARRAY, self.arrays[0], "shade"),
                                                  (g.GL_TEXTURE_2D_ARRAY, self.arrays[1], "relief"))):
            g.glActiveTexture(g.GL_TEXTURE0 + unit)
            g.glBindTexture(kind, tex)
            s.set(name, unit)
        g.glActiveTexture(g.GL_TEXTURE0 + 2)
        g.glBindTexture(g.GL_TEXTURE_2D, self.depth if self.fbo else 0)

    @staticmethod
    def _lamps(s, lights):
        s.set("lamps", len(lights))
        if lights:
            _row(s, "lamp_at", g.glUniform4fv, [(*p, reach) for p, _, reach in lights])
            _row(s, "lamp", g.glUniform3fv, [tuple(c) for _, c, _ in lights])

    def _whole_frame(self, s):
        """What's the same for all that's drawn in a frame."""
        look = self.look
        if self.planet is not None:
            self.planet._air(s, look)
        else:
            for k, v in (("middle", (0.0, -1e9, 0.0)), ("ground", 1.0), ("air", (0.0, 0.0, 0.0, 0.0)), ("thin", 0.0),
                         ("under", 0.0),
                         ("sun", look.sun), ("sunlight", tuple(c * 2.6 for c in look.colour))):
                s.set(k, v)
        s.set("outside", self.outside)
        s.set("above", self.sky)
        s.set("below", self.ground)
        _row(s, "tile", g.glUniform1fv, surfaces.TILE)
        self.shade(s, 2)
