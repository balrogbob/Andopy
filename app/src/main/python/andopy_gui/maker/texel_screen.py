"""The texel look for games drawn with hifi_view and planet_view, where everything moves: 3D pixel art whose pixels stay
put on things as you turn and walk (texel splatting, after Dylan Ebert, arXiv 2603.14587, as andopy_texel does it for
levels that stand still).

andopy_texel captures a level round a point into a cube of texels and draws each as a little square. Here nothing's
captured: the picture's drawn once, as ever, and for each pixel of the screen it's worked out which texel's square, of
those round a point that keeps still, would be seen there, and what's at that texel's middle. So whatever is drawn comes
out in texels, ships, seas, people and all, and it costs about as much however much there is.

    texels = texel_screen.Texels(256)                    # texels along a face of the cube, 640 at most
    f = texels.begin(frame)                              # draw into f's size from here on
    ... texels.take(look, near, far)                     # after each part of the depth's range, before it's cleared
    texels.finish(look, [texel_screen.held(0.9), texels.shell("deck", turn, eye, 1.5, reach=60.0), ...])

A shell is what's within some reach of the eye and the point its texels are seen from, which goes along with whatever
they should stay put on: the hands, the ship one's in, the planet. The last one has all the rest.
"""
import numpy as np

from andopy_gui import scene
from andopy_gui.gl import gles as g

SIZES = (96, 128, 192, 256, 384, 512, 640)
BANDS, BLEND, SHELLS = 32.0, 0.4, 3                      # steps of light; seconds from one point to the next

_VS = """#version 300 es
layout(location = 0) in vec3 position;
void main() { gl_Position = vec4(position.xy, 0.0, 1.0); }
"""

_TAKE_FS = """#version 300 es
precision highp float;
precision highp sampler2D;
uniform sampler2D depth;
uniform vec2 slope;                                      // how far aside a step ahead is, at the picture's edge
uniform vec2 near_far;                                   // one over each
out uvec2 geo;                                           // how far ahead, and the way the surface faces
float ahead(ivec2 p) { return 1.0 / mix(near_far.x, near_far.y, texelFetch(depth, p, 0).r); }
vec3 at(ivec2 p, vec2 size) { return ahead(p) * vec3(((vec2(p) + 0.5) / size * 2.0 - 1.0) * slope, -1.0); }
void main() {
    ivec2 p = ivec2(gl_FragCoord.xy), most = textureSize(depth, 0) - 1;
    if (texelFetch(depth, p, 0).r >= 1.0) discard;
    vec2 size = vec2(most + 1);
    vec3 c = at(p, size);
    vec3 a = at(min(p + ivec2(1, 0), most), size) - c, b = c - at(max(p - ivec2(1, 0), ivec2(0)), size);
    vec3 d = at(min(p + ivec2(0, 1), most), size) - c, e = c - at(max(p - ivec2(0, 1), ivec2(0)), size);
    vec3 x = (abs(a.z) < abs(b.z) && p.x < most.x) || p.x == 0 ? a : b;
    vec3 y = (abs(d.z) < abs(e.z) && p.y < most.y) || p.y == 0 ? d : e;
    vec3 n = cross(x, y) / max(1e-12, abs(c.z) * abs(c.z) * slope.x * slope.y / size.x / size.y);
    float l = length(n);
    n = l > 0.0 ? n / l : vec3(0.0, 0.0, 1.0);
    if (dot(n, c) > 0.0) n = -n;
    vec2 o = n.xy / (abs(n.x) + abs(n.y) + abs(n.z));
    if (n.z < 0.0) o = (1.0 - abs(o.yx)) * vec2(o.x >= 0.0 ? 1.0 : -1.0, o.y >= 0.0 ? 1.0 : -1.0);
    geo = uvec2(floatBitsToUint(-c.z), packSnorm2x16(o));
}
"""

_SHOW_FS = """#version 300 es
precision highp float;
precision highp int;
precision highp sampler2D;
precision highp usampler2D;
uniform sampler2D colour;
uniform usampler2D geo;
uniform vec2 slope, shown;                               // the size it's shown at
uniform vec2 corner;
uniform float n, bands, outlines;
uniform int shells;
uniform float reach[SHELLS], fade[SHELLS];
uniform mat3 turn[SHELLS], turned[SHELLS];               // from the eye's axes to the cube's: now, and before
uniform vec3 from[SHELLS], came[SHELLS];                 // where the cube's middle is from the eye, on its axes
out vec4 frag;
POSTER
struct Bit { float far; vec3 at, n; };                   // far 0: the sky
Bit bit(vec2 s) {
    ivec2 size = textureSize(geo, 0);
    uvec2 q = texelFetch(geo, clamp(ivec2(s * vec2(size)), ivec2(0), size - 1), 0).rg;
    Bit b;
    b.far = uintBitsToFloat(q.x);
    vec2 o = unpackSnorm2x16(q.y);
    b.n = vec3(o, 1.0 - abs(o.x) - abs(o.y));
    if (b.n.z < 0.0) b.n.xy = (1.0 - abs(o.yx)) * vec2(o.x >= 0.0 ? 1.0 : -1.0, o.y >= 0.0 ? 1.0 : -1.0);
    b.n = normalize(b.n);
    vec2 p = (floor(s * vec2(size)) + 0.5) / vec2(size);
    b.at = max(b.far, 1e-9) * vec3((p * 2.0 - 1.0) * slope, -1.0);
    return b;
}
vec2 spot(vec3 p) { return p.xy / -p.z / slope * 0.5 + 0.5; }
ivec3 cell(vec3 d, out vec3 c) {                         // a way's texel, and the way to the middle of that
    vec3 a = abs(d);
    int f = a.x >= a.y && a.x >= a.z ? 0 : a.y >= a.z ? 1 : 2;
    vec2 q = f == 0 ? d.yz / a.x : f == 1 ? d.xz / a.y : d.xy / a.z;
    vec2 k = clamp(floor((q * 0.5 + 0.5) * n), 0.0, n - 1.0);
    vec2 m = (k + 0.5) / n * 2.0 - 1.0;
    float s = (f == 0 ? d.x : f == 1 ? d.y : d.z) < 0.0 ? -1.0 : 1.0;
    c = f == 0 ? vec3(s, m) : f == 1 ? vec3(m.x, s, m.y) : vec3(m, s);
    return ivec3(f * 2 + (s < 0.0 ? 1 : 0), ivec2(k));
}
float best;
vec2 found;
Bit mid;
void attempt(vec2 s, vec3 ray, float grain) {            // the texel of what's at s: does it cover the ray?
    if (any(lessThan(s, vec2(0.0))) || any(greaterThanEqual(s, vec2(1.0)))) return;
    Bit b = bit(s);
    int i = 0;
    float far = b.far > 0.0 ? length(b.at) : 1e30;
    while (i < shells - 1 && far > reach[i]) i++;
    bool old = grain > fade[i];
    mat3 A = old ? turned[i] : turn[i];
    vec3 o = old ? came[i] : from[i], c, un;
    if (b.far <= 0.0) {
        ivec3 k = cell(A * b.at, c);
        vec3 w = c * A;
        if (w.z > -1e-4) return;
        vec2 m = spot(w);
        if (cell(A * ray, un) != k || bit(m).far > 0.0 || best < 1e29) return;
        best = 1e29;
        found = m;
        mid.far = 0.0;
        return;
    }
    vec3 d = A * b.at - o, N = A * b.n;
    float seen = dot(d, N) / length(d), mine = dot(b.at, b.n) / far;
    if (far < 1.3 * length(o) || seen * mine <= 0.0 || abs(seen) < 0.3 * abs(mine)) {   // (badly seen from there)
        o = vec3(0.0);
        d = A * b.at;
    }
    ivec3 k = cell(d, c);
    float t = dot(d, N) / dot(c, N);
    vec3 a = abs(d);
    float flat_ = max(a.x, max(a.y, a.z));
    if (!(t > 0.3 * flat_ && t < 3.0 * flat_)) t = flat_;
    vec3 p = (c * t + o) * A;
    if (p.z > -1e-4) return;
    vec2 m = spot(p);
    if (any(lessThan(m, vec2(0.0))) || any(greaterThanEqual(m, vec2(1.0)))) m = s;
    Bit there = bit(m);
    if (there.far <= 0.0 || abs(there.far + p.z) > 0.06 * there.far) return;
    float z = 1e30;
    float w = dot(p, b.n) / dot(ray, b.n);               // on the surface
    if (w > 0.0 && cell(A * (ray * w) - o, un) == k) z = w;
    else {                                               // on a square across the way to it
        vec3 q = (k.x < 2 ? vec3(1, 0, 0) : k.x < 4 ? vec3(0, 1, 0) : vec3(0, 0, 1)) * A;
        w = dot(p, q) / dot(ray, q);
        if (w > 0.0 && cell(A * (ray * w) - o, un) == k) z = w * 1.02;
    }
    if (z < best) { best = z; found = m; mid = there; }
}
float edge(vec2 m, vec2 wide) {                          // -1 before something further off, 1 along a crease
    vec3 to = normalize(-mid.at);
    for (int i = 0; i < 4; i++) {
        vec2 s = m + wide * (i == 0 ? vec2(1, 0) : i == 1 ? vec2(-1, 0) : i == 2 ? vec2(0, 1) : vec2(0, -1));
        Bit b = bit(clamp(s, 0.0, 0.9999));
        if (b.far <= 0.0) continue;
        vec3 d = b.at - mid.at;
        if (b.far > mid.far * 1.04 && dot(d, mid.n) < -0.03 * mid.far) return -1.0;
        if (abs(b.far - mid.far) < 0.03 * mid.far && dot(b.n, mid.n) < 0.7)
            return dot(mid.n, to) > dot(b.n, to) ? 1.0 : -1.0;
    }
    return 0.0;
}
void main() {
    vec2 s = (gl_FragCoord.xy - corner) / shown;
    vec3 ray = vec3((s * 2.0 - 1.0) * slope, -1.0);
    vec2 wide = 0.9 / n / slope;                         // about a texel, on the screen
    float grain = fract(52.9829189 * fract(dot(floor(gl_FragCoord.xy), vec2(0.06711056, 0.00583715))));
    best = 1e30;
    found = s;
    mid.far = 0.0;
    attempt(s, ray, grain);
    for (int i = 0; i < 9; i++)
        if (i != 4) attempt(s + wide * 0.5 * vec2(i % 3 - 1, i / 3 - 1), ray, grain);
    float e = outlines > 0.0 && mid.far > 0.0 ? edge(found, wide) : 0.0;
    frag = vec4(tx_posterize(textureLod(colour, found, 0.0).rgb * (1.0 + 0.16 * e), bands), 1.0);
}
"""


class _Frame:
    """The frame a picture's drawn into."""

    def __init__(self, f, w, h):
        self.width, self.height, self.aspect, self.dt = w, h, f.width / max(1, f.height), getattr(f, "dt", 0.0)


def held(reach):
    """A shell for what goes along with the eye: hands, and what's in them."""
    return reach, None


class Texels:
    """See the module doc."""

    def __init__(self, size=256, outlines=True):
        self.size, self.outlines = max(16, min(max(SIZES), int(size))), outlines
        self.made, self.points, self.shaders = None, {}, None

    # ------------------------------------------------------------------ the picture it's made from
    def begin(self, f, fov=66.0):
        """Draws into its own picture from here on: gives a frame of that one's size."""
        self.back = int(g.glGetIntegerv(g.GL_FRAMEBUFFER_BINDING))
        rect = np.zeros(4, np.int32)
        g.glGetIntegerv(g.GL_VIEWPORT, rect)
        self.rect = tuple(int(v) for v in rect)
        w, h = self.rect[2:]
        # four pixels to a texel are enough, however big it's shown
        k = min(1.0, max(0.4, 4.0 * self.size * np.tan(np.radians(fov / 2)) / max(1, h)))
        w, h = max(1, round(w * k)), max(1, round(h * k))
        if self.made is None or self.made[0] != (w, h):
            self._make(w, h)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, self.made[1])
        g.glViewport(0, 0, w, h)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, self.made[2])
        g.glClearBufferuiv(g.GL_COLOR, 0, np.zeros(4, np.uint32))
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, self.made[1])
        g.glDepthMask(True)
        g.glClear(g.GL_DEPTH_BUFFER_BIT)
        return _Frame(f, w, h)

    def _make(self, w, h):
        self.delete()
        if self.shaders is None:
            from andopy_texel import _POSTER
            poster = _POSTER.replace("(lab.x - 0.5) * 0.05",  # (the dark of space stays black)
                                     "(lab.x - 0.5) * 0.05 * smoothstep(0.1, 0.45, lab.x)")
            self.shaders = [scene.Shader(_VS, _TAKE_FS), scene.Shader(_VS, _SHOW_FS.replace("POSTER", poster).replace(
                "SHELLS", str(SHELLS)))]
            self.whole = scene.Mesh([(-1, -1, 0), (3, -1, 0), (-1, 3, 0)])
        shots = []
        for inner, form, kind, how in ((g.GL_RGBA8, g.GL_RGBA, g.GL_UNSIGNED_BYTE, g.GL_LINEAR),
                                       (g.GL_DEPTH_COMPONENT24, g.GL_DEPTH_COMPONENT, g.GL_UNSIGNED_INT, g.GL_NEAREST),
                                       (g.GL_RG32UI, g.GL_RG_INTEGER, g.GL_UNSIGNED_INT, g.GL_NEAREST)):
            t = g.glGenTextures(1)
            g.glBindTexture(g.GL_TEXTURE_2D, t)
            g.glTexImage2D(g.GL_TEXTURE_2D, 0, inner, w, h, 0, form, kind, None)
            for k, v in ((g.GL_TEXTURE_MIN_FILTER, how), (g.GL_TEXTURE_MAG_FILTER, how),
                         (g.GL_TEXTURE_WRAP_S, g.GL_CLAMP_TO_EDGE), (g.GL_TEXTURE_WRAP_T, g.GL_CLAMP_TO_EDGE)):
                g.glTexParameteri(g.GL_TEXTURE_2D, k, v)
            shots.append(t)
        whole, sides = g.glGenFramebuffers(1), g.glGenFramebuffers(1)
        for fbo, colour, depth in ((whole, shots[0], shots[1]), (sides, shots[2], None)):
            g.glBindFramebuffer(g.GL_FRAMEBUFFER, fbo)
            g.glFramebufferTexture2D(g.GL_FRAMEBUFFER, g.GL_COLOR_ATTACHMENT0, g.GL_TEXTURE_2D, colour, 0)
            if depth is not None:
                g.glFramebufferTexture2D(g.GL_FRAMEBUFFER, g.GL_DEPTH_ATTACHMENT, g.GL_TEXTURE_2D, depth, 0)
        g.glBindTexture(g.GL_TEXTURE_2D, 0)
        self.made = (w, h), whole, sides, shots

    def delete(self):
        if self.made is not None:
            g.glDeleteFramebuffers([self.made[1], self.made[2]])
            g.glDeleteTextures(self.made[3])
            self.made = None

    def _slope(self, look):
        t = float(np.tan(np.radians(look.fov / 2)))
        return t * look.aspect, t

    def _plain(self):
        for k in (g.GL_DEPTH_TEST, g.GL_BLEND, g.GL_CULL_FACE):
            g.glDisable(k)
        g.glDepthMask(False)

    def take(self, look, near, far):
        """Keeps how far off things are, of what's been drawn since the depth was last cleared."""
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, self.made[2])
        self._plain()
        s = self.shaders[0].use()
        g.glActiveTexture(g.GL_TEXTURE0)
        g.glBindTexture(g.GL_TEXTURE_2D, self.made[3][1])
        s.set("depth", 0)
        s.set("slope", self._slope(look))
        s.set("near_far", (1.0 / near, 1.0 / far))
        self.whole.draw()
        g.glBindTexture(g.GL_TEXTURE_2D, 0)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, self.made[1])
        g.glDepthMask(True)
        g.glEnable(g.GL_DEPTH_TEST)

    # ------------------------------------------------------------------ the points they're seen from
    def shell(self, name, turn, eye, cell, reach=1e30, up=None, key=None, now=0.0):
        """What's within `reach` of the eye, in texels that stay put on something: turn is the (3, 3) matrix from its
        axes to the chart's, eye where the eye is on them. When that's gone `cell` metres, they're seen from there
        instead, one fading into the other. up: which way is up there (its axes' y otherwise); key: another key is
        another thing, with nothing to fade from."""
        turn, eye = np.asarray(turn, float)[:3, :3], np.asarray(eye, float)
        was = self.points.get(name)
        if was is None or was[0] != key or np.linalg.norm(eye - was[1][1]) > max(cell * 6, 20.0):
            here = self._point(eye, up)
            was = self.points[name] = [key, here, here, now - 9.0]
        elif np.linalg.norm(eye - was[1][1]) > cell and now - was[3] >= BLEND:
            was[1:] = [self._point(eye, up), was[1], now]
        both = [(A @ turn.T, A @ (p - eye)) for A, p in was[1:3]]
        return reach, both, min(1.0, max(0.0, (now - was[3]) / BLEND))

    @staticmethod
    def _point(eye, up):
        if up is None:
            return np.eye(3), eye.copy()
        y = np.asarray(up, float) / np.linalg.norm(up)
        x = np.cross((0.0, 1.0, 0.0) if abs(y[1]) < 0.9 else (1.0, 0.0, 0.0), y)
        x /= np.linalg.norm(x)
        return np.stack([x, y, np.cross(x, y)]), eye.copy()

    def finish(self, look, shells):
        """Shows it, in texels, where the picture was to go."""
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, self.back)
        g.glViewport(*self.rect)
        self._plain()
        s = self.shaders[1].use()
        for unit, (name, t) in enumerate((("colour", self.made[3][0]), ("geo", self.made[3][2]))):
            g.glActiveTexture(g.GL_TEXTURE0 + unit)
            g.glBindTexture(g.GL_TEXTURE_2D, t)
            s.set(name, unit)
        s.set("slope", self._slope(look))
        s.set("shown", tuple(map(float, self.rect[2:])))
        s.set("corner", tuple(map(float, self.rect[:2])))
        s.set("n", float(self.size))
        s.set("bands", BANDS)
        s.set("outlines", 1.0 if self.outlines else 0.0)
        shells = sorted(shells, key=lambda q: q[0])[-SHELLS:]
        s.set("shells", len(shells))
        back = np.asarray(look.view, float)[:3, :3].T    # from the eye's axes to the chart's
        for i, q in enumerate(shells):
            both, k = (q[1], q[2]) if q[1] is not None else ([(look.view[:3, :3], np.zeros(3))] * 2, 1.0)
            s.set(f"reach[{i}]", q[0])
            s.set(f"fade[{i}]", k)
            for (A, o), a, b in zip(both, ("turn", "turned"), ("from", "came")):
                s.set(f"{a}[{i}]", (np.asarray(A, float) @ back).astype(np.float32))
                s.set(f"{b}[{i}]", tuple(map(float, o)))
        self.whole.draw()
        g.glBindTexture(g.GL_TEXTURE_2D, 0)
        g.glActiveTexture(g.GL_TEXTURE0)
        g.glBindTexture(g.GL_TEXTURE_2D, 0)
        g.glDepthMask(True)
        g.glEnable(g.GL_DEPTH_TEST)
