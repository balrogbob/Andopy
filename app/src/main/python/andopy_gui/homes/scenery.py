"""What's over the street of homes (street.py) and under it: a sky that isn't quite right, whatever the hour, and lawns,
pavements and a road that go on for ever.

    s = Scenery()
    s.at_hour(18.0)                           # sun, colour, sky, ground: what the light's like then
    s.sky(look, time); s.ground(look, eye, view)     # view: the maker.hifi_view.View, for its shadows
"""
import math

import numpy as np

from andopy_gui import scene
from andopy_gui.gl import gles as g
from andopy_gui.homes import street
from andopy_gui.maker import planet_view

FAR = 150.0                                              # metres: there's nothing to be seen of it further on
# the hour; the sky overhead and at its edge; the clouds; the sun: its colour, and how high and which way it is
HOURS = (
    (0.0, (0.02, 0.05, 0.14), (0.13, 0.10, 0.30), (0.20, 0.13, 0.38), (0.30, 0.38, 0.62), 48, 215),
    (5.0, (0.08, 0.20, 0.34), (0.62, 0.42, 0.55), (0.62, 0.36, 0.50), (0.42, 0.40, 0.55), 14, 118),
    (7.0, (0.10, 0.42, 0.62), (0.95, 0.62, 0.58), (0.98, 0.72, 0.72), (1.00, 0.62, 0.50), 12, 122),
    (10.0, (0.10, 0.26, 0.74), (0.48, 0.66, 0.93), (0.96, 0.97, 1.00), (1.00, 0.95, 0.84), 42, 28),
    (14.0, (0.09, 0.22, 0.72), (0.44, 0.60, 0.92), (0.96, 0.97, 1.00), (1.00, 0.95, 0.84), 50, 332),
    (17.0, (0.20, 0.38, 0.66), (0.80, 0.78, 0.66), (1.00, 0.88, 0.70), (1.00, 0.80, 0.52), 24, 300),
    (19.0, (0.78, 0.16, 0.24), (1.00, 0.55, 0.12), (1.00, 0.72, 0.30), (1.00, 0.42, 0.18), 11, 292),
    (20.5, (0.20, 0.05, 0.28), (0.94, 0.12, 0.72), (0.45, 0.10, 0.45), (0.72, 0.26, 0.72), 14, 284),
    (22.0, (0.04, 0.10, 0.24), (0.24, 0.14, 0.44), (0.26, 0.14, 0.44), (0.32, 0.36, 0.66), 40, 230),
    (24.0, (0.02, 0.05, 0.14), (0.13, 0.10, 0.30), (0.20, 0.13, 0.38), (0.30, 0.38, 0.62), 48, 215),
)

_HEAD = """#version 300 es
precision highp float;
precision highp sampler2D;
float rnd(vec2 p) { p = fract(p * vec2(0.1031, 0.1030)); p += dot(p, p.yx + 33.33); return fract((p.x + p.y) * p.x); }
float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(rnd(i), rnd(i + vec2(1, 0)), f.x), mix(rnd(i + vec2(0, 1)), rnd(i + vec2(1, 1)), f.x), f.y);
}
float cloud(vec2 p) {
    float a = 0.5, s = 0.0;
    for (int i = 0; i < 5; i++) { s += a * noise(p); p = mat2(0.8, -0.6, 0.6, 0.8) * p * 2.03 + 7.1; a *= 0.5; }
    return s;
}
"""
_VS = """#version 300 es
precision highp float;
layout(location = 0) in vec3 position;
uniform mat4 view, projection;
uniform vec3 at;
out vec3 v_at;
void main() {
    v_at = position + at;
    gl_Position = projection * view * vec4(v_at, 1.0);
}
"""
_SKY = _HEAD + """
in vec3 v_at;
uniform vec3 top, edge, clouds, sun, sunlight;
uniform float time, stars;
out vec4 frag;
void main() {
    vec3 d = normalize(v_at);
    float up = max(d.y, 0.0);
    vec3 c = mix(edge, top, 1.0 - pow(1.0 - min(up * 1.35, 1.0), 2.4));
    float s = max(dot(d, sun), 0.0);
    c += sunlight * (pow(s, 900.0) * 1.6 + pow(s, 14.0) * 0.16);
    vec2 q = d.xz / (up + 0.22);
    float n = cloud(q * 0.85 + vec2(time * 0.0012, 3.0)), m = cloud(q * 3.4 + 11.0);
    float a = smoothstep(0.52, 0.70, n + (m - 0.5) * 0.24) * smoothstep(0.015, 0.12, up);
    c = mix(c, mix(edge, clouds, 0.45 + 0.55 * smoothstep(0.5, 0.75, n)), a * 0.85);
    vec3 e = abs(d);
    vec2 k = (e.x > e.y && e.x > e.z ? d.yz / e.x : e.y > e.z ? d.zx / e.y : d.xy / e.z) * 40.0;
    float w = clamp(fwidth(k.x) + fwidth(k.y), 0.10, 0.45), r = rnd(floor(k) + 5.0);
    vec2 o = vec2(rnd(floor(k) + 7.0), rnd(floor(k) + 19.0)) * 0.6 + 0.2 - fract(k);
    c += stars * (1.0 - a) * step(0.965, r) * smoothstep(w * 0.8, 0.0, length(o)) * (0.4 + 18.0 * (r - 0.965));
    frag = vec4(c, 1.0);
}
"""
_GROUND = _HEAD + """
in vec3 v_at;
uniform vec3 eye, sun, sunlight, above, edge;
uniform vec4 lamp_at[16];
uniform vec3 lamp[16];
uniform int lamps;
out vec4 frag;
""" + planet_view._SHADE + """
const float WALK = %f, KERB = %f, ROAD = %f, WIDE = %f;
float line(float x, float w) {                           // a line at 0, as thick as can be seen
    float p = fwidth(x);
    return clamp((w - abs(x)) / max(p, 1e-4) + 0.5, 0.0, 1.0) * min(1.0, 2.0 * w / max(p, 1e-4));
}
void main() {
    vec3 p = v_at + eye;
    float far = length(v_at), near = exp(-far * 0.10), mid = KERB + ROAD * 0.5;
    float z = mid - abs(p.z - mid), x = p.x;             // (the far side of the road is as this one)
    float small = noise(p.xz * 46.0), patch_ = cloud(p.xz * 0.35), n = noise(p.xz * 9.0);
    vec3 c, up = vec3(0.0, 1.0, 0.0);
    if (z < WALK) {
        float blade = mix(0.5, noise(vec2(p.x * 95.0, p.z * 31.0)) * 0.7 + small * 0.3, near);
        c = mix(vec3(0.055, 0.19, 0.028), vec3(0.115, 0.31, 0.045), patch_ * 0.7 + blade * 0.55 * (0.4 + near));
        c *= 0.90 + 0.10 * step(0.5, fract(p.x / 1.1)) * smoothstep(60.0, 10.0, far);        // (somebody mows it)
        up = normalize(vec3((small - 0.5) * 0.5 * near, 1.0, (n - 0.5) * 0.5 * near));
    } else if (z < KERB) {
        c = vec3(0.46, 0.42, 0.38) * (0.86 + 0.20 * patch_ + 0.12 * (small - 0.5) * near);
        float slab = max(line(mod(x + 0.8, 1.6) - 0.8, 0.012), line(z - KERB + 0.17, 0.010));
        c *= 1.0 - 0.45 * slab;
        c *= 1.0 - 0.5 * smoothstep(0.62, 0.70, noise(p.xz * 1.7 + 40.0)) * smoothstep(0.55, 0.6, n) * near;
    } else {
        c = vec3(0.060, 0.062, 0.070) * (0.8 + 0.5 * patch_);
        c += (step(0.80, small) * 0.10 - step(small, 0.2) * 0.02) * near;
        float crack = abs(cloud(p.xz * 0.5 + 9.0) - 0.5);
        c *= 1.0 - 0.6 * smoothstep(0.006, 0.0, crack) * near;
        c = mix(c, vec3(0.10, 0.10, 0.10), smoothstep(KERB + 0.5, KERB, z) * 0.6);
    }
    float open_ = 1.0;
    vec3 light = sunlight * 2.6 * max(dot(up, sun), 0.0) * in_sun(v_at, vec3(0.0, 1.0, 0.0)) + above * open_;
    for (int i = 0; i < lamps; i++) {
        vec3 l = lamp_at[i].xyz - v_at;
        float d = length(l), k = clamp(1.0 - d / lamp_at[i].w, 0.0, 1.0);
        light += lamp[i] * k * k * max(l.y / d, 0.0) / (0.35 + 9.6 * d * d / (lamp_at[i].w * lamp_at[i].w));
    }
    c *= light;
    c = max(c, 0.0) * 0.5;
    c = pow(c * (2.51 * c + 0.03) / (c * (2.43 * c + 0.59) + 0.14), vec3(0.4545));
    frag = vec4(mix(c, edge, smoothstep(55.0, 140.0, far)), 1.0);
}
""" % (street.WALK, street.KERB, street.ROAD, street.WIDE)


def light(hour):
    """What it's like then: {"top", "edge", "clouds", "sunlight", "sun", "stars", "above", "below", "night"}."""
    hour %= 24.0
    k = max(i for i, q in enumerate(HOURS[:-1]) if q[0] <= hour)
    a, b = HOURS[k], HOURS[k + 1]
    t = (hour - a[0]) / (b[0] - a[0])
    t = t * t * (3 - 2 * t)
    out = {n: np.array(a[i]) * (1 - t) + np.array(b[i]) * t
           for i, n in enumerate(("top", "edge", "clouds", "sunlight"), 1)}
    up, turn = (math.radians(a[i] + ((b[i] - a[i] + 180) % 360 - 180 if i == 6 else b[i] - a[i]) * t) for i in (5, 6))
    out["sun"] = np.array((math.sin(turn) * math.cos(up), math.sin(up), math.cos(turn) * math.cos(up)))
    out["stars"] = max(0.0, 1.0 - float(out["top"].sum()) * 1.6)
    out["above"] = 0.30 * out["top"] + 0.38 * out["edge"] + 0.05
    out["below"] = 0.16 * out["edge"] + 0.10 * out["sunlight"] + 0.02
    out["night"] = max(0.0, min(1.0, (0.9 - float(out["sunlight"].sum()) * 0.45) * 3.0))
    return out


class Scenery:
    """See the module's doc."""

    def __init__(self, hour=10.0):
        self.shaders = scene.Shader(_VS, _SKY), scene.Shader(_VS, _GROUND)
        self.ball = scene.Mesh.sphere(80.0, 32, 20)
        z0, z1 = street.KERB, street.KERB + street.ROAD
        low, e = -street.LOW, 0.004                      # (the kerbs' own faces, a hair behind their edges)
        rows = ((-FAR, z0, 0.0, 0.0), (z0 - e, z0 - e, 0.0, low), (z0 - e, z1 + e, low, low),
                (z1 + e, z1 + e, low, 0.0), (z1, FAR + z1, 0.0, 0.0))
        pos, idx = [], []
        for a, b, y, y1 in rows:                             # (in strips: a point that's far off is a point that's inexact)
            for k in range(12):
                n, x = len(pos), -FAR + k * FAR / 6
                pos += [(x, y, a), (x + FAR / 6, y, a), (x + FAR / 6, y1, b), (x, y1, b)]
                idx += [n, n + 2, n + 1, n, n + 3, n + 2]
        self.plane = scene.Mesh(pos, None, None, None, idx)
        self.at_hour(hour)

    def at_hour(self, hour):
        self.now = light(hour)

    def sky(self, look, time=0.0):
        s = self.shaders[0].use()
        self._set(s, look, 0.05, 200.0)
        for k in ("top", "edge", "clouds", "sun", "sunlight", "stars"):
            s.set(k, self.now[k] if k == "stars" else tuple(float(v) for v in self.now[k]))
        s.set("time", time)
        s.set("at", (0.0, 0.0, 0.0))
        g.glDepthMask(False)
        self.ball.draw()
        g.glDepthMask(True)

    def _set(self, s, look, near, far):
        g.glEnable(g.GL_DEPTH_TEST)
        g.glDisable(g.GL_CULL_FACE)
        s.set("view", look.view)
        s.set("projection", look.projection(near, far))

    def ground(self, look, eye, view):
        s = self.shaders[1].use()
        self._set(s, look, 0.05, 200.0)
        eye = np.asarray(eye, float)
        along = round(eye[0] / 21.0) * 21.0
        s.set("at", (along - eye[0], -eye[1], -eye[2]))
        s.set("eye", (eye[0] % (21.0 * 8), eye[1], eye[2]))
        for k in ("sun", "sunlight", "above", "edge"):
            s.set(k, tuple(float(v) for v in self.now[k]))
        s.set("lamps", len(view.lights))
        for i, (p, c, reach) in enumerate(view.lights):
            s.set(f"lamp_at[{i}]", tuple(p) + (reach,))
            s.set(f"lamp[{i}]", c)
        view.shade(s, 2)
        self.plane.draw()
        g.glActiveTexture(g.GL_TEXTURE0)
