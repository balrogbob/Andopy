"""Clouds with a top, a bottom and an inside, for flying games and for anything as tall as they are.

    layer = clouds.Layer(base=420.0, top=640.0, cover=0.5, seed=3)      # heights in metres

    layer.step(dt)                                      # the wind takes them along
    sky.apply(r.lights)
    layer.apply(r.lights, cam.position)                 # in a cloud: the fog of it; under one: less sun
    r.begin(cam, frame)
    sky.draw(r)
    ...                                                 # the land, and everything else that's solid
    layer.draw(r)                                       # the clouds, and light falling through the gaps in them

Real volumetric clouds look far into the air for every pixel, and a phone can't keep that up. These are a few flat
pictures, one above another: each shows where the cloud is at its height, narrower towards the top and flat below.
Seen from above, from below or from the side that reads as a cloud with a shape. Each picture fades as you come to its
height, and inside there's fog in its place, thick only where there is cloud: so you fly into one, and out of it again
into clear air with more of them round you. What's solid hides them and stands up through them. The light beams are
done the same way, as a few thin sheets in front of you that are lit where the sun finds a gap.

PUFF is the shape itself, in GLSL, for other shaders (planets have their clouds from it: andopy_gui.maker.planet_view).
"""
import math

import numpy as np

from andopy_gui import _platform, scene
from andopy_gui.gl import gles as g

PUFF = """
// how much cloud there is at a height (0: the bottom of the layer, 1: its top), by how cloudy it is there and how
// lumpy it is close to (both 0 to 1). Flat below, heaped up above, and soft all round
const vec2 LEAN = vec2(0.9, -0.55);       // (the lumps aren't the same at every height: this far aside, for each up)
float puff(float cloudy, float lumps, float up) {
    float edge = up < 0.12 ? 0.42 - 3.0 * up : 0.06 + 0.62 * pow((up - 0.12) / 0.88, 1.5);
    return smoothstep(0.0, 0.34, cloudy + (lumps - 0.5) * 0.55 * smoothstep(0.02, 0.35, cloudy) - edge);
}
"""

_VS = """#version 300 es
precision highp float;
layout(location = 0) in vec3 position;
uniform mat4 view, projection;
uniform vec3 eye;
uniform float high, reach;
out vec3 v_at;
void main() {
    v_at = vec3(eye.x + position.x * reach, high, eye.z + position.z * reach);
    gl_Position = projection * view * vec4(v_at, 1.0);
}
"""

_FS = """#version 300 es
precision highp float;
in vec3 v_at;
uniform sampler2D shapes;
uniform vec3 eye, sun, sunlight, skylight, fog;
uniform vec2 gone;                       // how far the wind has taken them
uniform float high, reach, size, cover, up, step_, pixel, apart, deep, mist, fog_near, fog_far;
out vec4 frag;
""" + PUFF + """
float cloudy(vec2 p, float soft) {
    return clamp((textureLod(shapes, p / size, soft).r - 1.0 + cover) * 1.9, 0.0, 1.0);
}
void main() {
    vec3 way = v_at - eye;
    float far = length(way);
    way /= max(far, 1e-3);
    // each pixel looks a little above or below its picture's height, so their edges don't show as steps
    float grain = fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)));
    float off = fract(52.9829189 * grain + up * 4.326) * 0.999 - 0.5;
    float steep = max(abs(way.y), 0.035) * sign(way.y + 1e-6), here = clamp(up + off * step_, 0.0, 1.0);
    vec2 slip = way.xz / steep * (here - up) * deep;
    slip *= min(1.0, 0.20 * far / max(length(slip), 1e-3));
    vec2 p = v_at.xz + gone + slip;
    float soft = log2(max(1.0, far / size * 1.2));
    float fine = log2(max(1.0, far * pixel / size * 2200.0));              // (as sharp as the screen can show)
    float c = cloudy(p, soft);
    if (c <= 0.0) discard;
    vec2 q = p - slip * 0.75, lean = LEAN * up * deep;                       // (they're too small for that: less)
    float lumps = 0.62 * textureLod(shapes, (q + lean) / size * 4.3, fine).g
                  + 0.38 * textureLod(shapes, (q.yx - lean) / size * 13.7, fine + 1.67).g;
    float a = puff(c, lumps, here);
    a = 1.0 - pow(1.0 - min(a, 0.985) * 0.9, clamp(1.0 / max(abs(way.y), 0.12), 1.0, 5.0) * apart);
    a *= 1.0 - smoothstep(reach * 0.55, reach * 0.97, far);
    a *= smoothstep(0.0, deep * 0.22, abs(high - eye.y));                  // (the fog has it from there)
    if (a < 0.004) discard;
    vec2 to = sun.xz / max(sun.y, 0.22) * deep;
    float over = cloudy(p + to * (1.1 - here), soft + 1.0);                // (what's between it and the sun)
    float side = clamp((c - cloudy(p + to * 0.25, soft)) * 2.2 + 0.5, 0.0, 1.0);          // (the side it's on)
    float lit = mix(0.36, 0.80, here) * mix(1.0, 0.45, over * (1.0 - 0.7 * here)) * (0.50 + 0.55 * lumps + 0.45 * side);
    float rim = pow(max(dot(way, sun), 0.0), 7.0) * (1.0 - a) * 0.8;
    vec3 colour = sunlight * (lit + rim) * 0.72 + skylight * (0.78 + 0.16 * here);
    float hazy = clamp((far - fog_near) / max(fog_far - fog_near, 1.0), 0.0, 1.0);
    hazy = max(hazy * 0.82, 1.0 - exp(-far * mist));
    frag = vec4(mix(min(colour, vec3(1.0)), fog, hazy), a);
}
"""

_SHEET_VS = """#version 300 es
precision highp float;
layout(location = 0) in vec3 position;
uniform mat4 back;                       // from the screen to the far side of what's seen
uniform float part, depth;               // how much of the way there this is, and its depth on the screen
out vec3 v_way;
void main() {
    vec4 p = back * vec4(position.xy, 1.0, 1.0);
    v_way = p.xyz / p.w * part;
    gl_Position = vec4(position.xy, depth, 1.0);
}
"""

_BEAM_FS = """#version 300 es
precision highp float;
in vec3 v_way;
uniform sampler2D shapes;
uniform vec3 eye, sun, sunlight;
uniform vec2 gone;
uniform float base, size, cover, bright;
out vec4 frag;
void main() {
    vec3 at = eye + v_way, way = normalize(v_way);
    if (at.y > base) discard;
    vec2 p = at.xz + gone + sun.xz / max(sun.y, 0.16) * (base - at.y);
    float c = clamp((textureLod(shapes, p / size, 1.5).r - 1.0 + cover) * 1.9, 0.0, 1.0);
    float through = 1.0 - smoothstep(0.03, 0.30, c);
    float mu = max(dot(way, sun), 0.0);
    float fade = smoothstep(0.0, 0.45, 1.0 - at.y / base);
    frag = vec4(sunlight * through * fade * (0.10 + 0.9 * mu * mu * mu * mu) * bright, 0.0);
}
"""

_MIST_FS = """#version 300 es
precision highp float;
in vec3 v_way;
uniform vec4 colour;
uniform float low;                       // only what's under the horizon: where the land or the sea has ended
out vec4 frag;
void main() { frag = vec4(colour.rgb, colour.a * mix(1.0, 1.0 - smoothstep(-0.012, 0.03, normalize(v_way).y), low)); }
"""

_KEPT = {}


def _kept(name, make):
    if name not in _KEPT:
        _KEPT[name] = make()
    return _KEPT[name]


def shapes(size=512, seed=0):
    """A picture of clouds that tiles, (size, size, 4) of uint8: R how cloudy it is, in broad heaps, each part of 0 to 1
    as common as any other (so cover is the share of the sky they take); G their lumps."""
    rng = np.random.default_rng(seed)
    f = np.hypot(*np.meshgrid(np.fft.fftfreq(size) * size, np.fft.fftfreq(size) * size))

    def noise(low, high, slope):
        keep = np.where((f >= low) & (f <= high), 1.0 / np.maximum(f, 1.0) ** slope, 0.0)
        a = np.fft.ifft2(np.fft.fft2(rng.normal(size=(size, size))) * keep).real
        return a / a.std()

    def heaps(n):
        """Round lumps, n across: 1 in the middle of each, down to 0."""
        at = np.arange(size) * n / size
        x, y = np.meshgrid(at, at)
        i, j, off = x.astype(int), y.astype(int), rng.random((n, n, 2))
        best = np.full((size, size), 9.0)
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                o = off[(j + b) % n, (i + a) % n]
                best = np.minimum(best, (i + a + o[..., 0] - x) ** 2 + (j + b + o[..., 1] - y) ** 2)
        return 1.0 - np.minimum(1.0, best)

    def even(a):
        """As much of every value as of any other."""
        out = np.empty(size * size)
        out[np.argsort(a, axis=None)] = np.linspace(0.0, 1.0, size * size)
        return out.reshape(size, size)

    broad = even(noise(1, 9, 1.5) + 0.55 * noise(4, 40, 1.4) + 1.1 * heaps(11) + 0.5 * heaps(23))
    lumps = even(heaps(13) + 0.55 * heaps(27) + 0.3 * heaps(55) + 0.10 * noise(20, 120, 0.8))
    out = np.full((size, size, 4), 255, np.uint8)
    out[..., 0], out[..., 1] = broad * 255, lumps * 255
    return out


def sample(a, u, v):
    """A tiling picture's value (0 to 1) at a place on it, as the GPU has it: u across and v up, a tile to 1."""
    h, w = a.shape
    x, y = u * w - 0.5, (1.0 - v) * h - 0.5
    i, j = math.floor(x), math.floor(y)
    p, q = x - i, y - j
    i, j, i1, j1 = i % w, j % h, (i + 1) % w, (j + 1) % h
    return ((float(a[j, i]) * (1 - p) + float(a[j, i1]) * p) * (1 - q) +
            (float(a[j1, i]) * (1 - p) + float(a[j1, i1]) * p) * q) / 255.0


def smooth(a, b, x):
    x = min(1.0, max(0.0, (x - a) / (b - a)))
    return x * x * (3 - 2 * x)


def puff(cloudy, lumps, up):
    """PUFF, here: how much cloud there is."""
    edge = 0.42 - 3.0 * up if up < 0.12 else 0.06 + 0.62 * ((up - 0.12) / 0.88) ** 1.5
    return smooth(0.0, 0.34, cloudy + (lumps - 0.5) * 0.55 * smooth(0.02, 0.35, cloudy) - edge)


COVERS = {"day": 0.42, "dawn": 0.46, "dusk": 0.48, "night": 0.4, "overcast": 0.74, "storm": 0.82}


def cover(sky):
    """How much of the sky has clouds under one of procgen.Sky's pictures ("day", "overcast"...)."""
    return COVERS.get(sky, 0.45)


class Layer:
    """A layer of cloud over a flat world. base, top: metres up; cover: the share of the sky it takes, 0 to 1; size:
    how wide the picture of it is before it comes again; wind: metres a second, (x, z); slices: how many pictures, one
    above another (None: fewer on a phone); beams: whether light is seen falling through the gaps (None: on a PC)."""

    def __init__(self, base=420.0, top=640.0, cover=0.5, seed=0, size=None, wind=(7.0, 3.0), slices=None, beams=None):
        phone = _platform.on_android()
        self.base, self.top, self.cover, self.wind = float(base), float(top), float(cover), wind
        self.size = float(size or (top - base) * 16.0)
        self.slices = slices or (4 if phone else 7)
        self.beams = (not phone) if beams is None else beams
        self.pixels = shapes(256 if phone else 512, seed)
        self.gone = np.array([seed * 137.0 % self.size, seed * 61.0 % self.size])
        self.inside = 0.0
        self.fog = (0.8, 0.82, 0.86)
        self._tex = None

    def step(self, dt):
        self.gone = (self.gone + np.asarray(self.wind, float) * dt) % self.size

    # ------------------------------------------------------------------ what's where
    def cloudy(self, x, z):
        """How cloudy it is over (or under) a place, 0 to 1."""
        x, z = x + self.gone[0], z + self.gone[1]
        return min(1.0, max(0.0, (sample(self.pixels[:, :, 0], x / self.size, z / self.size) - 1.0 + self.cover) * 1.9))

    def thick(self, at):
        """How thick the cloud is at a place, 0 (clear air) to 1."""
        x, y, z = (float(v) for v in at)
        up = (y - self.base) / (self.top - self.base)
        if not 0.0 < up < 1.0:
            return 0.0
        c = self.cloudy(x, z)
        if c <= 0.0:
            return 0.0
        x, z, p = x + self.gone[0], z + self.gone[1], self.pixels[:, :, 1]
        a, b, k, m = 0.9 * (y - self.base), -0.55 * (y - self.base), 4.3 / self.size, 13.7 / self.size       # (LEAN)
        return puff(c, 0.62 * sample(p, (x + a) * k, (z + b) * k) + 0.38 * sample(p, (z - a) * m, (x - b) * m), up)

    def shadow(self, at, sun):
        """How much of the sun's light the clouds leave at a place under them, 0.35 to 1. sun: the way to it."""
        y = float(at[1])
        if y >= self.top or sun[1] <= 0.05:
            return 1.0
        k = max(0.0, self.base - y) / max(float(sun[1]), 0.16)
        c = self.cloudy(at[0] + sun[0] * k, at[2] + sun[2] * k)
        return 1.0 - 0.65 * min(1.0, c * 2.2) * min(1.0, (self.top - y) / (self.top - self.base))

    # ------------------------------------------------------------------ drawing
    def apply(self, lights, eye):
        """The light and the fog where the eye is (after the sky's and the weather's own, before begin())."""
        sun = -np.asarray(lights.sun_dir, float)
        sun /= max(1e-6, np.linalg.norm(sun))
        self._sun, self._light = sun, tuple(float(c) for c in lights.sun)
        self._sky = tuple(float(c) for c in lights.ambient)
        self._air = tuple(lights.fog), lights.fog_near, lights.fog_far if lights.fog_far > 0 else 1e9
        self.inside = k = self.thick(eye)
        deep = self.top - self.base
        up = min(1.0, max(0.0, (float(eye[1]) - self.base) / deep))
        bright = 0.42 + 0.28 * up
        self.fog = tuple(min(1.0, s * bright + a * 0.8) for s, a in zip(self._light, self._sky))
        shade = self.shadow(eye, sun)
        lights.sun = tuple(c * shade for c in lights.sun)
        if k > 0.0:
            (colour, near, far), sight = self._air, deep * 0.55
            w = min(1.0, k * 1.6)
            lights.fog = tuple(a * (1 - w) + b * w for a, b in zip(colour, self.fog))
            lights.fog_near = near * (1 - w)
            lights.fog_far = 1.0 / (1.0 / max(far, 1.0) + k / sight)
        return lights

    @staticmethod
    def _tall():
        rect = np.zeros(4, np.int32)
        g.glGetIntegerv(g.GL_VIEWPORT, rect)
        return int(rect[3])

    @staticmethod
    def _mist(full, back, colour, low):
        """Fog over the sky alone. low: 1.0 for only the part of it that's under the horizon."""
        g.glDepthFunc(g.GL_LEQUAL)
        s = _kept("mist", lambda: scene.Shader(_SHEET_VS, _MIST_FS)).use()
        for name, v in (("back", back), ("part", 1.0), ("depth", 1.0), ("low", low),
                        ("colour", tuple(map(float, colour)))):
            s.set(name, v)
        full.draw()
        g.glDepthFunc(g.GL_LESS)

    def draw(self, r):
        """Goes after all that's solid. apply() has to have been called for this frame."""
        if self._tex is None:
            self._tex = scene.Texture(self.pixels, smooth=True, repeat=True)
        eye = np.asarray(r.camera.position, float)
        view, proj = np.asarray(r._view), np.asarray(r._proj)
        sheet = _kept("sheet", lambda: scene.Mesh([(-1, 0, -1), (1, 0, -1), (1, 0, 1), (-1, 0, -1), (1, 0, 1),
                                                   (-1, 0, 1)]))
        deep, far = self.top - self.base, float(proj[2, 3] / (proj[2, 2] + 1.0))
        reach = min(far * 0.97, self.size * 2.5)
        mist = self.inside / (deep * 0.22)
        g.glEnable(g.GL_BLEND)
        g.glDepthMask(False)
        g.glDisable(g.GL_CULL_FACE)
        g.glBlendFunc(g.GL_SRC_ALPHA, g.GL_ONE_MINUS_SRC_ALPHA)
        self._tex.bind(0)
        s = _kept("cloud", lambda: scene.Shader(_VS, _FS)).use()
        for name, v in (("view", view), ("projection", proj), ("eye", eye), ("reach", reach), ("shapes", 0),
                        ("sun", self._sun), ("sunlight", self._light), ("skylight", self._sky), ("gone", self.gone),
                        ("size", self.size), ("cover", self.cover), ("apart", 7.0 / self.slices),
                        ("step_", 1.0 / self.slices),
                        ("pixel", 2.0 / float(proj[1, 1]) / max(1, self._tall())), ("deep", deep),
                        ("mist", mist), ("fog", self.fog if self.inside > 0 else self._air[0]),
                        ("fog_near", self._air[1]), ("fog_far", self._air[2])):
            s.set(name, tuple(map(float, v)) if isinstance(v, (tuple, np.ndarray)) and np.ndim(v) == 1 else v)
        full = _kept("screen", lambda: scene.Mesh([(-1, -1, 0), (3, -1, 0), (-1, 3, 0)]))
        turn = np.array(view, np.float64)
        turn[:3, 3] = 0
        back = np.linalg.inv(np.asarray(proj, np.float64) @ turn).astype(np.float32)
        if self._air[2] < 1e8:
            self._mist(full, back, (*self._air[0], 1.0), 1.0)
            s.use()
        ups = [(k + 0.5) / self.slices for k in range(self.slices)]
        highs = [(abs(self.base + u * deep - eye[1]), u) for u in ups]
        for _, u in sorted(highs, reverse=True):         # (far to near, over you and under you alike)
            s.set("high", self.base + u * deep)
            s.set("up", u)
            sheet.draw()
        if self.inside > 0.0:                            # the sky has no depth of its own: the fog hides it here
            self._mist(full, back, (*self.fog, 1.0 - math.exp(-self.inside * 5.0)), 0.0)
        elif self.beams and eye[1] < self.base and self._sun[1] > 0.06 and 0.05 < self.cover < 0.95:
            g.glBlendFunc(g.GL_ONE, g.GL_ONE)
            s = _kept("beam", lambda: scene.Shader(_SHEET_VS, _BEAM_FS)).use()
            for name, v in (("back", back), ("shapes", 0), ("eye", tuple(map(float, eye))),
                            ("sun", tuple(map(float, self._sun))), ("sunlight", self._light),
                            ("gone", tuple(map(float, self.gone))), ("base", self.base), ("size", self.size),
                            ("cover", self.cover), ("bright", 0.15 * min(1.0, self.cover * 2.0))):
                s.set(name, v)
            for k in range(7):
                d = min(far * 0.9, self.base * 0.35 * 1.55 ** k)
                s.set("part", d / far)
                s.set("depth", float((proj[2, 2] * -d + proj[2, 3]) / d))
                full.draw()
        g.glDisable(g.GL_BLEND)
        g.glDepthMask(True)
        r.resume()
