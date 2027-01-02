"""A whole planet on the screen, from a ball among the stars to the grass at your feet, without a break: its ground (a
procibattle worldground.Ground, in patches that split as they come near), its sea, its air, its clouds and its sun.

    view = planet_view.PlanetView(space.planet("terran", seed=4), body)      # body: a deepspace.Body
    sky = planet_view.Sky(system_sky)                                        # a space.SpaceSky, behind everything
    # each frame, with the camera at the middle of its own world (0, 0, 0) and the chart's axes:
    look = planet_view.Look(camera, frame, at, sun=(the way to the sun), colour=(1, 1, 1), time=t)
    view.follow(look)                      # which patches are wanted; what isn't there yet is made on a thread
    sky.draw(look, view)                   # the stars, the sun and the air
    other.draw(look)                       # planets further off: a Ball each, the furthest first
    view.scene(look, ships)                # the ground, the sea and the clouds, with whatever ships(near, far) draws
    view.lights(look, renderer.lights)     # so that what stands there is lit as the ground is

Everything is drawn from where the eye is: the ground's places are worked out in doubles, taken from the eye's, and only
then handed over, so nothing shakes however big the planet is. The planet itself is drawn at the size deepspace.Body
says it has from there; its air goes with it.
"""
import math
import queue
import os
import threading
import time

import andopy_noise
import numpy as np

from andopy_gui import _platform, clouds, scene, stereo
from andopy_gui.gl import gles as g
from procibattle import groundwork, worldground

def thicker(high, r):
    """How many times as deep as it is the air's drawn, from so high over a planet of radius r: from the ground as it
    is, and from space a good deal deeper, and thinner for it, so that it's a globe of its own round the planet."""
    x = min(1.0, max(0.0, (high / r - 0.02) / 0.45))
    return 1.0 + 2.2 * x * x * (3 - 2 * x)


AIR = {  # how blue, how hazy and how thick each kind's air is: (what it scatters, r g b per km), haze, height (m)
    "terran": ((0.0058, 0.0135, 0.0331), 0.004, 8500.0), "ocean": ((0.0050, 0.0140, 0.0340), 0.006, 9000.0),
    "jungle": ((0.0070, 0.0150, 0.0280), 0.010, 9000.0), "city": ((0.0085, 0.0130, 0.0250), 0.016, 8500.0),
    "desert": ((0.0140, 0.0150, 0.0170), 0.014, 9000.0), "arid": ((0.0085, 0.0055, 0.0035), 0.010, 11000.0),
    "ice": ((0.0045, 0.0100, 0.0220), 0.003, 7000.0), "tundra": ((0.0055, 0.0125, 0.0290), 0.005, 8000.0),
    "lava": ((0.0170, 0.0080, 0.0045), 0.030, 9000.0), "toxic": ((0.0100, 0.0160, 0.0050), 0.030, 10000.0),
}

_AIR = """
uniform highp vec3 middle;        // of the planet, from the eye (the true planet's metres)
uniform highp float ground;       // its radius
uniform vec4 air;                 // what the air scatters (r g b, per metre at the ground), and its haze
uniform highp float thin;         // the height over which it thins (0: none)
uniform vec3 sun;                 // the way to it
uniform vec3 sunlight;
uniform highp float under;        // how far under water the eye is (metres), or 0
uniform vec3 murk;                // the water's colour
uniform vec4 mist;                // in a cloud: its colour, and how much of it there is in a metre

// how much air a ray from p goes through, up to its end
highp float depth_up(highp float r, float mu) {
    highp float h = max(r - ground, 0.0);
    highp float k = r / thin;
    float c = sqrt(1.5708 * k);                             // (Chapman's function, roughly)
    float up = c / ((c - 1.0) * abs(mu) + 1.0);
    if (mu >= 0.0) return thin * exp(-h / thin) * up;
    highp float low = r * sqrt(max(0.0, 1.0 - mu * mu));     // the lowest it comes
    if (low < ground) return 1e9;
    float c0 = sqrt(1.5708 * low / thin);
    return thin * (2.0 * c0 * exp(-(low - ground) / thin) - exp(-h / thin) * up);
}

// the light the air sends along a way, over so many metres, and in `through` how much comes past it
// what's seen through water, with the eye in it: only so far, and darker the deeper it is
vec3 sunk(vec3 way, highp float far, out vec3 through) {
    vec3 up = -normalize(middle);
    float climb = dot(way, up);
    float go = climb > 0.0 ? min(far, under / max(climb, 1e-4)) : far;
    vec3 tone = murk / max(max(murk.r, murk.g), max(murk.b, 0.02));
    vec3 lost = 0.0035 + 0.0150 * (1.0 - tone) * (1.0 - tone);
    through = exp(-lost * min(go, 1e5));
    float day = 0.05 + 0.95 * smoothstep(-0.12, 0.35, dot(up, sun));
    float deep_ = max(0.0, under - climb * min(go, 130.0));
    vec3 glow = tone * dot(sunlight, vec3(0.13)) * day * (0.045 + 0.60 * exp(-deep_ / 110.0));
    return glow * (1.0 - through);
}
vec3 dim(highp float deep_) {                    // what's left of the daylight so far down
    vec3 tone = murk / max(max(murk.r, murk.g), max(murk.b, 0.02));
    return mix(tone, vec3(1.0), exp(-deep_ / 14.0)) * (0.05 + 0.95 * exp(-deep_ / 120.0));
}
vec3 breathe(vec3 way, highp float from, highp float far, out vec3 through, const int steps) {
    if (under > 0.0) return sunk(way, far, through);
    through = vec3(1.0);
    if (thin <= 0.0 || far <= from) return vec3(0.0);
    vec3 beta = air.rgb;
    float haze = air.w, mu = dot(way, sun);
    float ray = 0.0597 * (1.0 + mu * mu);
    float gg = 0.76 * 0.76;
    float mie = 0.0796 * (1.0 - gg) / pow(1.0 + gg - 1.52 * mu, 1.5);
    vec3 sum = vec3(0.0);
    highp float gone = 0.0, t = from;
    for (int i = 0; i < steps; i++) {
        float a = float(i + 1) / float(steps);
        highp float t2 = from + (far - from) * a * a;        // (finer near the eye)
        highp float m = 0.5 * (t + t2), dt = t2 - t;
        highp vec3 p = way * m - middle;
        highp float r = length(p);
        highp float here = exp(-max(r - ground, 0.0) / thin) * dt;
        gone += here * 0.5;
        highp float to_sun = depth_up(r, dot(p, sun) / r);
        vec3 lost = exp(-(beta + haze * 1.1) * min(gone + to_sun, 1e8));
        sum += here * lost;
        gone += here * 0.5;
        t = t2;
    }
    through = exp(-(beta + haze * 1.1) * min(gone, 1e8));
    return sunlight * sum * (beta * ray + haze * mie) * 7.0;
}

// what's left of the sun's light at a place (from the eye)
vec3 sun_at(highp vec3 p) {
    highp vec3 q = p - middle;
    highp float r = length(q);
    float mu = dot(q, sun) / r;
    float low = -sqrt(max(0.0, 1.0 - (ground / r) * (ground / r)));
    float up = smoothstep(low - 0.012, low + 0.012, mu);
    if (under > 0.0) return sunlight * up * dim(max(0.0, ground - r));
    if (thin <= 0.0) return sunlight * up;
    highp float d = depth_up(max(r, ground + 1.0), max(mu, low + 0.002));
    return sunlight * up * exp(-(air.rgb + air.w * 1.1) * min(d, 1e8));
}
vec3 sky_light(highp vec3 p, float up) {
    float day = smoothstep(-0.18, 0.35, dot(normalize(p - middle), sun));
    vec3 blue = thin > 0.0 ? mix(vec3(0.5), air.rgb / max(air.b, max(air.r, air.g)), 0.55) * 0.42 : vec3(0.03);
    vec3 sky = (sunlight * blue * day + vec3(0.045, 0.055, 0.080)) * (0.72 + 0.28 * up);
    return under > 0.0 ? sky * dim(max(0.0, ground - length(p - middle))) : sky;
}
vec3 film(vec3 c) {
    c = max(c, 0.0) * 0.5;
    return pow(c * (2.51 * c + 0.03) / (c * (2.43 * c + 0.59) + 0.14), vec3(0.4545));
}
vec3 linear(vec3 c) { return pow(max(c, 0.0), vec3(2.2)); }
"""

_GROUND_VS = """#version 300 es
precision highp float;
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 2) in float shut;      // how far from the daylight, 0 to 1 (only what's been dug has it)
layout(location = 3) in vec4 color;      // rgb, and how much grass
layout(location = 4) in vec3 slide;
layout(location = 5) in vec3 normal2;
layout(location = 6) in vec3 color2;
layout(location = 7) in vec3 mixed;      // sand, rock, snow
layout(location = 8) in vec3 glow;
uniform mat4 view, projection;
uniform mat4 turned;
uniform vec3 offset;                     // of the patch's origin from the eye (the planet's axes and metres)
uniform vec3 tiles;                      // where the origin is among the tiles
uniform vec2 sliding;
uniform float size;
out vec3 v_at, v_tile, v_normal, v_own, v_color, v_glow, v_here;
out vec4 v_mix;
out float v_shut;
void main() {
    float k = smoothstep(sliding.x, sliding.y, length(position + offset));
    vec3 p = position + slide * k;
    v_tile = p + tiles;
    v_own = normalize(mix(normal, normal2, k));
    v_normal = mat3(turned) * v_own;
    v_color = mix(color.rgb, color2, k);
    v_mix = vec4(color.a, mixed);
    v_glow = glow;
    v_shut = shut;
    v_here = p + offset;
    v_at = mat3(turned) * (p + offset);
    gl_Position = projection * view * vec4(v_at * size, 1.0);
}
"""

# How much of the sun gets past what's drawn in hifi_view's two shadow maps: the near one, and round it the wide one.
_SHADE = """
uniform highp sampler2D dark;                            // side by side: the near one, the wide one
uniform highp mat4 shade_at, wide_at;
uniform float shadowy, wide;                             // how wide a texel is, or 0; whether there's a wide one
float past(highp vec3 p, float side, float bias) {
    if (p.z <= 0.0 || p.z >= 1.0) return 1.0;
    float sum = 0.0;
    for (int i = -1; i <= 1; i++)
        for (int j = -1; j <= 1; j++) {
            vec2 q = p.xy + vec2(float(i), float(j)) * shadowy * 1.2;
            sum += texture(dark, vec2((q.x + side) * 0.5, q.y)).r + bias > p.z ? 1.0 : 0.0;
        }
    return sum / 9.0;
}
float in_sun(highp vec3 at, vec3 n) {
    if (shadowy <= 0.0) return 1.0;
    float bias = 0.0006 + 0.0022 * (1.0 - max(dot(n, sun), 0.0)), much = 1.0;
    highp vec3 p = (shade_at * vec4(at, 1.0)).xyz * 0.5 + 0.5;
    float edge = smoothstep(0.42, 0.49, max(abs(p.x - 0.5), abs(p.y - 0.5)));
    if (edge > 0.0 && wide > 0.0) {
        highp vec3 w = (wide_at * vec4(at, 1.0)).xyz * 0.5 + 0.5;
        float far = smoothstep(0.40, 0.49, max(abs(w.x - 0.5), abs(w.y - 0.5)));
        if (far < 1.0) much = mix(past(w, 1.0, bias), 1.0, far);
    }
    return edge < 1.0 ? mix(past(p, 0.0, bias), much, edge) : much;
}
"""

_GROUND_FS = """#version 300 es
precision highp float;
precision mediump sampler2D;
in vec3 v_at, v_tile, v_normal, v_own, v_color, v_glow;
in highp vec3 v_here;
in vec4 v_mix;
in float v_shut;
uniform highp mat4 pit[2];               // from the eye, in the planet's axes, to the axes of what's been dug
uniform sampler2D gone0, gone1;          // and where the ground's own face isn't there any more
uniform int pits;
uniform sampler2D grass, sand, rock, snow;
uniform float wet;                       // the sea's level counts
uniform vec4 lamp_at[8];                 // lights by night, from the eye, and how far each reaches
uniform vec3 lamp[8];
uniform int lamps;
uniform vec3 deep;
uniform highp float scale;
out vec4 frag;
""" + _AIR + _SHADE + """
vec4 three(sampler2D t, vec3 p, vec3 w) {
    return texture(t, p.zy) * w.x + texture(t, p.xz) * w.y + texture(t, p.xy) * w.z;
}
vec4 ground_like(vec3 p, vec3 w) {
    vec4 a = vec4(0.0);
    if (v_mix.x > 0.02) a += three(grass, p, w) * v_mix.x;
    if (v_mix.y > 0.02) a += three(sand, p, w) * v_mix.y;
    if (v_mix.z > 0.02) a += three(rock, p, w) * v_mix.z;
    if (v_mix.w > 0.02) a += three(snow, p, w) * v_mix.w;
    return a / max(dot(v_mix, vec4(1.0)), 0.05);
}
bool open_(highp vec3 q, sampler2D t) {
    return abs(q.x) < 127.0 && abs(q.z) < 127.0 && abs(q.y) < 200.0 && texture(t, q.zx / 256.0 + 0.5).r > 0.5;
}
void main() {
    if (pits > 0 && open_((pit[0] * vec4(v_here, 1.0)).xyz, gone0)) discard;
    if (pits > 1 && open_((pit[1] * vec4(v_here, 1.0)).xyz, gone1)) discard;
    float far = length(v_at);
    vec3 way = v_at / far;
    vec3 n = normalize(v_normal);
    vec3 w = pow(abs(normalize(v_own)), vec3(4.0));
    w /= w.x + w.y + w.z;
    float close = 1.0 - smoothstep(25.0, 140.0, far), near = 1.0 - smoothstep(300.0, 2600.0, far);
    float some = 1.0 - smoothstep(6000.0, 40000.0, far);
    vec3 d = vec3(1.0);
    float high = 0.5;
    if (close > 0.0) {
        vec4 a = ground_like(v_tile / 3.0, w);
        d *= mix(vec3(1.0), a.rgb * 2.0, close);
        high = mix(0.5, a.a, close);
    }
    if (near > 0.0) d *= mix(vec3(1.0), ground_like(v_tile / 32.0, w).rgb * 2.0, near * 0.8);
    if (some > 0.0) d *= mix(vec3(1.0), ground_like(v_tile / 512.0, w).rgb * 2.0, some * 0.8);
    vec3 c = linear(clamp(v_color, 0.0, 1.0)) * d * d;
    c = mix(vec3(dot(c, vec3(0.30, 0.59, 0.11))), c, 0.62) * vec3(1.06, 1.0, 0.94);   // (no lawn is that green)
    vec3 dx = dFdx(v_at), dy = dFdy(v_at);               // (the bumps, from how high the picture is)
    float hx = dFdx(high), hy = dFdy(high);
    vec3 bump = (cross(dy, n) * hx + cross(n, dx) * hy) / max(dot(dx, cross(dy, n)), 1e-9);
    if (close > 0.0) n = normalize(n - clamp(bump * 0.05, -0.5, 0.5) * close);
    vec3 up = normalize(v_at - middle);
    float lit = max(dot(n, sun), 0.0);
    if (lit > 0.0 && far * scale < 1200.0) lit *= in_sun(v_at * scale, normalize(v_normal));
    lit *= 1.0 - smoothstep(0.55, 0.95, v_shut);
    vec3 light = sun_at(v_at) * lit * 1.25 + sky_light(v_at, dot(n, up)) * (1.0 - v_shut * 0.985);
    for (int i = 0; i < lamps; i++) {
        vec3 l = lamp_at[i].xyz - v_at;
        float e = length(l), k = clamp(1.0 - e / lamp_at[i].w, 0.0, 1.0), q = e / lamp_at[i].w;
        light += lamp[i] * k * k * (0.25 + 0.75 * max(dot(n, l) / e, 0.0)) / (0.35 + 9.6 * q * q);
    }
    vec3 out_ = c * light + linear(v_glow) * (1.0 - 0.85 * smoothstep(-0.1, 0.15, dot(up, sun))) * 1.3;
    vec3 through;
    vec3 haze = breathe(way, 0.0, far, through, 6);
    frag = vec4(mix(film(out_ * through + haze), mist.rgb, 1.0 - exp(-far * scale * mist.a)), 1.0);
}
"""

_SEA_FS = """#version 300 es
precision highp float;
in vec3 v_at, v_tile, v_normal, v_own, v_color, v_glow;
in vec4 v_mix;
uniform float time;
uniform vec3 deep;                       // its colour
uniform float burning;                   // it's lava
uniform highp vec2 part;                 // what's drawn of it now: from how far ahead of the eye, and up to where
uniform highp mat4 hollow[8];            // rooms with air in them, each a box from -1 to 1: it isn't there
uniform int hollows;
out vec4 frag;
""" + _AIR + """
vec3 waves(vec2 p, float t) {
    vec3 n = vec3(0.0);
    float a = 0.0;
    for (int i = 0; i < 6; i++) {
        a += 2.1;
        float k = 0.11 * pow(1.72, float(i));
        vec2 dir = vec2(cos(a), sin(a));
        float ph = dot(p, dir) * k + t * sqrt(9.8 * k) + sin(dot(p, dir.yx) * k * 0.37 + a);
        n.xy += dir * cos(ph) * 0.055;
    }
    return n;
}
void main() {
    highp float ahead = 1.0 / gl_FragCoord.w;
    if (ahead < part.x || ahead >= part.y) discard;
    for (int i = 0; i < hollows; i++) {
        vec3 q = abs((hollow[i] * vec4(v_at, 1.0)).xyz);
        if (max(q.x, max(q.y, q.z)) < 1.0) discard;
    }
    float far = length(v_at);
    vec3 way = v_at / far;
    vec3 up = normalize(v_at - middle);
    vec3 e = normalize(cross(vec3(0.31, 0.95, 0.11), up)), o = cross(up, e);
    vec2 p = abs(v_own.y) > 0.6 ? v_tile.xz : abs(v_own.x) > 0.6 ? v_tile.zy : v_tile.xy;
    float calm = 1.0 / (1.0 + far / 450.0);
    vec3 s = waves(p, time) * calm;
    vec3 n = normalize(up + e * s.x + o * s.y);
    if (under > 0.0) {                                   // from below: a bright round window, and a mirror about it
        float out_ = smoothstep(0.60, 0.74, dot(n, way) + s.x * 0.6);
        vec3 through, haze = sunk(way, far, through), tone = murk / max(max(murk.r, murk.g), max(murk.b, 0.02));
        float beam = pow(max(dot(normalize(way + n * 0.15), sun), 0.0), 90.0);
        vec3 dome = sky_light(v_at, 1.0) * 2.2 + sunlight * 1.6 * beam;
        float glint = clamp(0.5 + (s.x + s.y) * 6.0, 0.0, 1.0);
        vec3 c = mix(tone * sky_light(v_at, 1.0) * (0.25 + 0.35 * glint), dome * (0.75 + 0.35 * glint), out_);
        if (burning > 0.5) c = linear(deep) * 2.0;
        frag = vec4(film(c * through + haze), 1.0);
        return;
    }
    float see = max(dot(n, -way), 0.0);
    float mirror = 0.02 + 0.98 * pow(1.0 - see, 5.0);
    vec3 sunny = sun_at(v_at), dome = sky_light(v_at, 1.0) * 2.0;
    vec3 body = linear(deep) * (dome * 0.8 + sunny * max(dot(n, sun), 0.0) * 0.6);
    vec3 half_ = normalize(sun - way);
    float shine = pow(max(dot(n, half_), 0.0), mix(60.0, 420.0, calm)) * mix(0.8, 6.0, calm);
    vec3 c = mix(body, dome, mirror * 0.75) + sunny * shine * 0.6;
    float a = mix(0.86, 0.97, clamp(mirror * 2.0 + far / 3000.0, 0.0, 1.0));
    if (burning > 0.5) {
        float crust = sin(p.x * 0.13 + s.x * 9.0 + time * 0.1) * sin(p.y * 0.11 - s.y * 9.0) * 0.5 + 0.5;
        c = mix(linear(deep) * 2.2, vec3(0.03, 0.01, 0.01), smoothstep(0.35, 0.8, crust) * 0.8);
        a = 1.0;
    }
    vec3 through;
    vec3 haze = breathe(way, 0.0, far, through, 6);
    float fog = 1.0 - exp(-far * mist.a);
    frag = vec4(mix(film(c * through + haze), mist.rgb, fog), mix(a, 1.0, fog));
}
"""

_ALL_VS = """#version 300 es
precision highp float;
layout(location = 0) in vec3 position;
uniform mat4 back;                       // from the screen to the ways into the world
out vec3 v_way;
void main() {
    vec4 p = back * vec4(position.xy, 1.0, 1.0);
    v_way = p.xyz / p.w;
    gl_Position = vec4(position.xy, 1.0, 1.0);
}
"""

STAR = """float lump(vec3 p) {
    vec3 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    vec4 k = vec4(0.0, 1.0, 57.0, 58.0) + i.x + i.y * 57.0 + i.z * 113.0;
    vec4 a = fract(sin(k) * 43758.5453), b = fract(sin(k + 113.0) * 43758.5453);
    a = mix(a, b, f.z);
    a.xy = mix(a.xz, a.yw, f.x);
    return mix(a.x, a.y, f.y);
}
vec3 star_near(vec3 way, float mu) {     // the face of a star that fills a good part of the sky, and what's round it
    float wide = acos(clamp(mu, -1.0, 1.0)), half_ = acos(disc), r = wide / half_;
    vec3 side = normalize(cross(sun, vec3(0.13, 0.95, 0.28))), top = cross(side, sun);
    vec2 q = vec2(dot(way, side), dot(way, top)) / sin(half_);
    float turn = atan(q.y, q.x);
    float out_ = max(0.0, r - 1.0);
    float curl = lump(vec3(cos(turn) * 5.0, sin(turn) * 5.0, r * 2.5 - clock * 0.05));
    vec3 c = sunlight * (0.13 * exp(-out_ * 3.5) + 0.7 * curl * curl * exp(-out_ * 11.0));
    vec3 p = vec3(q, sqrt(max(0.0, 1.0 - dot(q, q))));
    float grain = lump(p * 34.0 + clock * 0.10) * 0.6 + lump(p * 80.0 - clock * 0.16) * 0.4;
    float spot = smoothstep(0.70, 0.86, lump(p * 3.1 + 7.0)), glow_ = lump(p * 7.0 + clock * 0.02);
    float heat = (0.25 + 0.75 * grain + 0.45 * glow_) * (0.55 + 0.45 * p.z) * (1.0 - 0.6 * spot);
    vec3 face = sunlight * mix(vec3(0.50, 0.14, 0.03), vec3(1.6, 1.05, 0.55), clamp(heat, 0.0, 1.2));
    return mix(face, c, smoothstep(0.994, 1.004, r));
}
"""

_SKY_FS = """#version 300 es
precision highp float;
in vec3 v_way;
uniform sampler2D stars;
uniform float disc;                      // how wide the sun is (the cosine of half its angle)
uniform float shown;                     // whether there's a planet here
uniform float clock;
out vec4 frag;
""" + _AIR + """
""" + STAR + """void main() {
    vec3 way = normalize(v_way), past = way;                 // (past: which way it goes on, beyond the air)
    if (shown > 0.5 && thin > 0.0 && under <= 0.0) {
        highp float b = dot(way, middle);
        highp vec3 to = middle - way * b;
        highp float near = length(to);
        if (b > 0.0) past = normalize(way + to / near * 0.045 * exp(-max(near - ground, 0.0) / (thin * 1.5)));
    }
    vec2 uv = vec2(atan(past.x, past.z) / 6.2831853 + 0.5, asin(clamp(past.y, -1.0, 1.0)) / 3.14159265 + 0.5);
    vec3 c = linear(textureLod(stars, uv, 0.0).rgb) * 2.2;
    float mu = dot(past, sun);
    float edge = smoothstep(disc - (1.0 - disc) * 0.12, disc, mu);
    float wide = acos(clamp(mu, -1.0, 1.0)) / max(acos(disc), 1e-4);
    if (disc < 0.995) c = c * (mu < disc ? 1.0 : 0.0) + star_near(past, mu);
    else c += sunlight * (edge * 30.0 + 0.9 / (1.0 + wide * wide * 0.6) + 0.04 / (1.0 + wide * 0.4));
    vec3 through = vec3(1.0), glow = vec3(0.0);
    if (under > 0.0) {
        glow = sunk(way, 1e6, through);
        frag = vec4(film(sky_light(way, 1.0) * 1.6 * through + glow), 0.0);
        return;
    }
    if (shown > 0.5 && thin > 0.0) {
        highp float b = dot(way, middle), cc = dot(middle, middle);
        highp float top = ground + thin * 9.0;
        highp float dd = cc - b * b;                          // how near the ray comes, squared
        if (dd < top * top) {
            highp float half_ = sqrt(top * top - dd);
            highp float from = max(0.0, b - half_), to = b + half_;
            if (to > 0.0) {
                if (dd < ground * ground && b > 0.0) to = max(from + 1.0, min(to, b - sqrt(ground * ground - dd)));
                glow = breathe(way, from, to, through, 20);
            }
        }
    }
    float day = smoothstep(0.004, 0.10, dot(glow, vec3(0.33)));                            // (no stars by day)
    c *= mix(1.0, clamp(edge, 0.0, 1.0), day);
    frag = vec4(film(c * through + glow), (1.0 - day) * dot(through, vec3(0.33)) * step(mu, disc));
}
"""

# the stars themselves: as sharp as the screen, however sharp it is
_STARS_VS = """#version 300 es
precision highp float;
layout(location = 0) in vec3 at;
layout(location = 1) in vec3 colour;
uniform mat4 view, projection;
out vec3 v_colour;
flat out float v_wide;
void main() {
    float much = max(colour.r, max(colour.g, colour.b));
    float big = smoothstep(0.30, 1.0, much);
    v_wide = 4.0 + 14.0 * big;                               // (the brightest have a glow)
    v_colour = pow(colour / max(much, 1e-3), vec3(1.8)) * (0.06 + 1.4 * much);
    gl_Position = projection * vec4(mat3(view) * at * 1e6, 1.0);
    gl_PointSize = v_wide;
}
"""

_STARS_FS = """#version 300 es
precision highp float;
in vec3 v_colour;
flat in float v_wide;
out vec4 frag;
void main() {
    float d = length(gl_PointCoord - 0.5) * v_wide;          // pixels
    float big = (v_wide - 4.0) / 14.0, r = 2.0 * d / v_wide;
    float glow = big * 0.30 * exp(-d * 0.55) * max(0.0, 1.0 - r * r);
    frag = vec4(v_colour * (exp(-d * d / (0.8 + 1.4 * big)) + glow), 1.0);
}
"""

_CLOUD_FS = """#version 300 es
precision highp float;
in vec3 v_way;
uniform sampler2D cover;                 // where they are, all round the planet
uniform sampler2D shapes;                // (clouds.shapes)
uniform mat4 turned;                     // from the chart's axes to the planet's
uniform highp float base, deep;          // the bottom of their layer, over the sea, and how thick it is
uniform int lower;                       // how many of the pictures are under the eye
uniform float time, beams, pixel;
out vec4 frag;
const int MANY = SLICES;
""" + clouds.PUFF + _AIR + """
vec2 chart(vec3 d) {
    return vec2(atan(d.x, d.z) / 6.2831853 + 0.5 + time * 3e-6, asin(clamp(d.y, -1.0, 1.0)) / 3.14159265 + 0.5);
}
vec2 round_(highp vec3 m, vec3 w, float wide, float soft) {       // the shapes, laid round the planet
    highp vec3 q = m / wide;
    vec2 a = vec2(0.0);
    if (w.x > 0.01) a += textureLod(shapes, q.zy, soft).rg * w.x;
    if (w.y > 0.01) a += textureLod(shapes, q.xz, soft).rg * w.y;
    if (w.z > 0.01) a += textureLod(shapes, q.xy, soft).rg * w.z;
    return a;
}
vec3 sides(vec3 d) {
    vec3 w = pow(abs(d), vec3(9.0));
    return w / (w.x + w.y + w.z);
}
float cloudy(vec3 d, highp vec3 m, vec3 w, float soft) {
    float c = textureLod(cover, chart(d), 0.0).a;
    float heaps = round_(m, w, 64000.0, soft).r;
    return clamp(c * 1.25 - 0.10 + (heaps - 0.52) * 1.15 * smoothstep(0.02, 0.35, c), 0.0, 1.0);
}
void main() {
    vec3 way = normalize(v_way);
    highp float b = dot(way, middle), cc = dot(middle, middle), dd = cc - b * b;
    bool hits = b > 0.0 && dd < ground * ground;
    vec3 sum = vec3(0.0);
    float left = 1.0;
    float off = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
    vec3 go = vec3(time * 6.0, 0.0, 0.0);
    for (int i = 0; i < MANY; i++) {                         // near to far
        int k = i < lower ? lower - 1 - i : i;
        if (i >= lower && hits) break;
        float up = (float(k) + 0.5) / float(MANY);
        highp float r = ground + base + deep * up, q = r * r - dd;
        if (q < 0.0) continue;
        q = sqrt(q);
        highp float t = i < lower ? b - q : b + q;
        if (t <= 0.0) continue;
        // (each pixel a little above or below, so that their edges aren't steps; less so close by)
        float here = up + (fract(off + up * 4.326) - 0.5) * min(1.0 / float(MANY), 0.25 * t * max(q / r, 0.02) / deep);
        r = ground + base + deep * here;
        q = sqrt(max(0.0, r * r - dd));
        t = max(1.0, i < lower ? b - q : b + q);
        highp vec3 p = way * t - middle;
        vec3 n = p / r;
        vec3 d = mat3(turned) * n, w = sides(d);
        highp vec3 m = d * ground + go;
        float tall = float(textureSize(shapes, 0).x), wide = t * pixel * tall;
        float c = cloudy(d, m, w, max(0.0, log2(max(1e-3, wide / 64000.0))));
        if (c <= 0.0) continue;
        highp vec3 lean = vec3(0.9, -0.55, 0.7) * up * deep;
        float lumps = 0.62 * round_(m + lean, w, 17000.0, max(0.0, log2(max(1e-3, wide / 17000.0)))).g
                      + 0.38 * round_(m - lean, w, 5300.0, max(0.0, log2(max(1e-3, wide / 5300.0)))).g;
        float a = puff(c, lumps, here), slant = max(abs(dot(n, way)), 0.12);
        a = 1.0 - pow(1.0 - min(a, 0.985) * 0.9, clamp(1.0 / slant, 1.0, 5.0) * 7.0 / float(MANY));
        a *= smoothstep(0.0, deep * 0.22, t);                // (the fog has it from there)
        if (i >= lower) a *= smoothstep(-0.01, 0.05, dot(n, way));
        if (a < 0.004) continue;
        highp vec3 ds = mat3(turned) * (sun - n * dot(n, sun)) / max(dot(n, sun), 0.22) * deep;
        float over = cloudy(d, m + ds * (1.1 - here), w, 1.0);
        float lit = mix(0.20, 0.72, here) * mix(1.0, 0.40, over * (1.0 - 0.6 * here)) * (0.35 + 0.95 * lumps);
        float rim = pow(max(dot(way, sun), 0.0), 8.0) * (1.0 - a) * 0.5;
        vec3 light = sun_at(p + middle) * (lit + rim) * 0.80
                     + sky_light(p + middle, 1.0) * (0.60 + 0.35 * here) * (0.7 + 0.6 * lumps);
        vec3 through;
        vec3 haze = breathe(way, i < lower ? max(0.0, t - thin * 8.0) : 0.0, t, through, 3);
        sum += left * a * film(vec3(0.92) * light * through + haze);
        left *= 1.0 - a;
        if (left < 0.02) break;
    }
    if (beams > 0.0 && !hits) {                              // light that falls through the gaps, in the air under them
        vec3 top = -normalize(middle);
        float rise = dot(sun, top), low = max(0.0, ground + base - sqrt(cc));
        float on = smoothstep(0.03, 0.12, rise) * smoothstep(0.0, 600.0, low), all_ = 0.0;
        if (on > 0.0) {
            float far = min(26000.0, low / max(dot(way, top), 0.05));
            for (int i = 0; i < 7; i++) {
                highp vec3 p = way * far * (float(i) + 0.3 + 0.7 * off) / 7.0;
                p += sun * (low - dot(p, top)) / max(rise, 0.05) - middle;
                vec3 d = mat3(turned) * normalize(p);
                all_ += 1.0 - smoothstep(0.05, 0.40, cloudy(d, d * ground + go, sides(d), 2.0));
            }
            float mu = max(dot(way, sun), 0.0);
            all_ = all_ / 7.0 * far / 26000.0 * (0.06 + 0.94 * mu * mu * mu * mu * mu * mu) * on * beams;
            sum += sun_at(vec3(0.0)) * all_ * left * 0.22;
        }
    }
    if (left > 0.996 && dot(sum, vec3(1.0)) < 0.003) discard;
    frag = vec4(sum, 1.0 - left);
}
"""


_MIST_FS = """#version 300 es
precision mediump float;
in vec3 v_way;
uniform vec4 colour;
out vec4 frag;
void main() { frag = colour; }
"""

_BALL_FS = """#version 300 es
precision highp float;
in vec3 v_way;
uniform sampler2D skin, night, cover;
uniform float cloudy;                    // whether its clouds are part of it
uniform mat4 turned;                     // from the chart's axes to the planet's
uniform float solid;                     // how much of the ball itself is drawn
uniform float limb;                      // the air round it, and not the ball
uniform vec4 ring;                       // inner and outer radius, seed, and whether there is one
uniform vec3 ringed;                     // its colour
out vec4 frag;
""" + _AIR + """
vec4 round_it(vec3 way) {   // the air round it, a globe you can see through, and some of it before its edge
    highp vec3 m = middle / ground;
    highp float b = dot(way, m);
    highp vec3 closest = way * b - m;
    highp float dd = dot(closest, closest), top = 1.0 + 9.0 * thin / ground;
    if (b <= 0.0 || dd >= top * top) return vec4(0.0);
    highp float half_ = sqrt(top * top - dd), to = dd < 1.0 ? b - sqrt(1.0 - dd) : b + half_;
    float much = dd < 1.0 ? 0.55 * smoothstep(0.55, 1.0, dd) : 1.0;
    vec3 through;
    vec3 glow = film(breathe(way, max(0.0, b - half_) * ground, to * ground, through, 8));
    float wide = fwidth(dd);
    much = mix(much, 1.0, smoothstep(1.0 - 3.0 * wide, 1.0 - wide, dd));
    return vec4(glow, 1.0 - through.g) * much;
}
float bands(float r) {
    float s = 0.0;
    for (int i = 0; i < 5; i++) {
        float k = 9.0 * pow(1.9, float(i));
        s += sin(r * k + ring.z * float(i + 1)) * pow(0.72, float(i));
    }
    return clamp(0.52 + 0.24 * s, 0.03, 1.0);
}
void main() {
    vec3 way = normalize(v_way);
    if (limb > 0.5) {
        frag = round_it(way);
        if (frag.a < 0.002 && dot(frag.rgb, vec3(1.0)) < 0.002) discard;
        return;
    }
    highp vec3 m = middle / ground;                          // (its radius is 1 from here)
    highp float b = dot(way, m), cc = dot(m, m);
    highp vec3 closest = way * b - m;                        // (this way it stays exact far off)
    highp float dd = dot(closest, closest);
    float pixel = length(fwidth(way)), wide = fwidth(dd);
    vec4 ball = vec4(0.0);
    highp float hit = 1e12;
    float edge = 1.0;
    if (dd < 1.0 && b > 0.0) {
        highp float q = sqrt(1.0 - dd);
        hit = b - q;
        vec3 n = normalize(closest - way * q), d = mat3(turned) * n;
        edge = 1.0 - smoothstep(1.0 - wide * 1.5, 1.0, dd);
        vec2 uv = vec2(atan(d.x, d.z) / 6.2831853 + 0.5, asin(clamp(d.y, -1.0, 1.0)) / 3.14159265 + 0.5);
        float lod = log2(max(1.0, hit * pixel * float(textureSize(skin, 0).x) * 0.13));
        vec3 c = linear(textureLod(skin, uv, lod).rgb), dark = linear(textureLod(night, uv, lod).rgb);
        c = mix(vec3(dot(c, vec3(0.30, 0.59, 0.11))), c, 0.62) * vec3(1.06, 1.0, 0.94);   // (as the ground is)
        c = mix(c, vec3(0.86), textureLod(cover, uv, lod).a * cloudy);
        vec3 p = way * hit * ground;
        float day = max(dot(n, sun), 0.0);
        vec3 light = sun_at(p) * day * 1.25 + sky_light(p, 1.0);
        if (ring.w > 0.5) {                                  // the ring's shadow
            vec3 s = mat3(turned) * sun;
            float t = -d.y / (abs(s.y) < 1e-4 ? 1e-4 : s.y);
            float r = length(d + s * t);
            if (t > 0.0 && r > ring.x && r < ring.y) light *= 1.0 - 0.6 * bands(r);
        }
        c = c * light + dark * (1.0 - 0.85 * smoothstep(-0.1, 0.15, dot(n, sun))) * 1.3;
        vec3 through;
        vec3 haze = breathe(way, max(0.0, (hit - 0.02) * ground), hit * ground, through, 4);
        ball = vec4(film(c * through + haze), edge) * solid;
        ball.rgb = film(c * through + haze) * ball.a;
    }
    if (ring.w > 0.5) {
        vec3 e = mat3(turned) * -m, w = mat3(turned) * way;
        float t = -e.y / (abs(w.y) < 1e-6 ? 1e-6 : w.y);
        highp vec3 p = e + w * t;
        float r = length(p);
        if (t > 0.0 && r > ring.x && r < ring.y) {
            vec3 s = mat3(turned) * sun;
            float dense = bands(r) * smoothstep(ring.x, ring.x + 0.04, r) * smoothstep(ring.y, ring.y - 0.06, r);
            float along = dot(p, s);
            float shade = along < 0.0 && length(p - s * along) < 1.0 ? 0.04 : 1.0;
            bool sunny = s.y * e.y > 0.0;
            vec3 c = linear(ringed) * sunlight * shade * (sunny ? 0.75 : 0.35) * (0.75 + 0.5 * dense);
            float a = dense * 0.92;
            vec4 it = vec4(film(c) * a, a);
            ball = t < hit ? it + ball * (1.0 - a) : ball + it * (1.0 - max(ball.a, edge * step(hit, 1e11)));
        }
    }
    if (ball.a < 0.002 && dot(ball.rgb, vec3(1.0)) < 0.002) discard;
    frag = ball;
}
"""


class Look:
    """Where the eye is, and what it's lit by, for one frame. camera: at (0, 0, 0), looking along the chart's axes; at:
    where that is on the chart; sun: the way to the sun."""

    def __init__(self, camera, frame, at, sun=(0.4, 0.5, 0.75), colour=(1.0, 0.96, 0.9), time=0.0, disc=0.0093):
        self.camera, self.frame, self.at, self.time, self.disc = camera, frame, at, time, disc
        self.sun = np.asarray(sun, float) / np.linalg.norm(sun)
        self.colour = colour
        self.view = np.asarray(camera.view_matrix(), np.float64)
        self.fov, self.aspect = camera.fov, frame.aspect
        self.aside = 0.0, 0.0                            # how far off the middle of the screen what's ahead is
        if scene.through is not None:                    # (in a headset it has another lens than its own)
            m = camera.projection_matrix(frame.aspect)
            self.fov, self.aside = 2 * math.degrees(math.atan(1 / float(m[1][1]))), (float(m[0][2]), float(m[1][2]))
        rect = np.zeros(4, np.int32)
        g.glGetIntegerv(g.GL_VIEWPORT, rect)
        self.rect = tuple(int(v) for v in rect)

    def projection(self, near, far):
        m = scene.perspective(self.fov, self.aspect, near, far)
        m[0, 2], m[1, 2] = self.aside
        return m

    def back(self):
        v = self.view.copy()
        v[:3, 3] = 0
        return np.linalg.inv(np.asarray(self.projection(0.5, 10.0), np.float64) @ v).astype(np.float32)

    def sides(self):
        """The view's four sides and what's behind it, as planes facing in: (5, 3) normals through the eye."""
        m = np.asarray(stereo.wide(self.projection(0.5, 10.0)), np.float64) @ self.view
        s = np.stack([m[3] + m[0], m[3] - m[0], m[3] + m[1], m[3] - m[1], m[3]])[:, :3]
        return s / np.linalg.norm(s, axis=1, keepdims=True)


def _turning(body, back=False):
    """The matrix from a planet's own axes to the chart's (back: the other way)."""
    m, way = np.eye(4), body.inside if back else body.outside
    m[:3, 0], m[:3, 1], m[:3, 2] = way((1.0, 0.0, 0.0)), way((0.0, 1.0, 0.0)), way((0.0, 0.0, 1.0))
    return m.astype(np.float32)


class _Patch:
    """A patch on the GPU."""

    def __init__(self, a):
        mix = a["mix"]
        self.mesh = m = scene.Mesh(a["pos"], a["nor"], None, np.concatenate([a["col"], mix[:, :1]], 1), a["idx"])
        for loc, data in ((4, a["slide"]), (5, a["nor2"]), (6, a["col2"]), (7, mix[:, 1:]), (8, a["glow"])):
            m.attribute(loc, data, 3)
        self.sea = None
        if a["sea"] is not None:
            pos, slide = a["sea"]
            n = len(pos)
            up = pos + a["origin"]
            up = (up / np.linalg.norm(up, axis=1, keepdims=True)).astype(np.float32)
            idx = a["idx"][(a["idx"] < n).all(1)]
            self.sea = scene.Mesh(pos, up, None, None, idx)
            for loc, data in ((4, slide), (5, up)):
                self.sea.attribute(loc, data, 3)
        self.origin, self.size, self.radius = a["origin"], a["size"], a["radius"]
        if a.get("shut") is not None:
            m.attribute(2, a["shut"][:, None], 1)
        self.tiles = {}
        self.used = 0

    def delete(self):
        self.mesh.delete()
        if self.sea is not None:
            self.sea.delete()


_SHARED = {}


def _shared(name, make):
    """What every planet uses: shaders and pictures."""
    if name not in _SHARED:
        _SHARED[name] = make()
    return _SHARED[name]


def _screen():
    return _shared("screen", lambda: scene.Mesh([(-1, -1, 0), (3, -1, 0), (-1, 3, 0)]))


def _shapes():
    return _shared("shape", lambda: clouds.shapes(256 if _platform.on_android() else 512, 5))


def _pictures():
    return [scene.Texture(p, smooth=True, repeat=True) for p in worldground.details()]


def helped():
    """Whether other processes make things for this one: on a PC they do."""
    return not _platform.on_android() and "ANDOPY_NO_HELPERS" not in os.environ


class _Dug:
    """What's been dug at one place (a groundwork.Delf) on the GPU: its blocks, and where the ground is gone."""

    def __init__(self, delf):
        self.delf, self.blocks, self.turn, self.gone = delf, {}, None, None

    def make(self, eye, until):
        """Some of what has changed, near the eye first: for so long (time.perf_counter), and one block at least."""
        d = self.delf
        if d.stale:
            size = groundwork.C * groundwork.CELL
            at = d.inn(eye)[0]
            for key in sorted(d.stale, key=lambda k: sum((at[i] / size - k[i] - 0.5) ** 2 for i in range(3))):
                a = d.arrays(key)
                old = self.blocks.pop(key, None)
                if old is not None:
                    old.delete()
                if a is not None:
                    self.blocks[key] = _Patch(a)
                if time.perf_counter() > until:
                    break
        if self.turn != d.turn and not d.stale:          # (the hole's not there before what's in it is)
            self.turn = d.turn
            if self.gone is None:
                self.gone = int(g.glGenTextures(1))
            g.glActiveTexture(g.GL_TEXTURE0)
            g.glBindTexture(g.GL_TEXTURE_2D, self.gone)
            g.glPixelStorei(g.GL_UNPACK_ALIGNMENT, 1)
            mask = np.ascontiguousarray((d.mask > 0).astype(np.uint8) * 255)
            g.glTexImage2D(g.GL_TEXTURE_2D, 0, g.GL_R8, mask.shape[1], mask.shape[0], 0, g.GL_RED, g.GL_UNSIGNED_BYTE,
                           mask)
            for a, b in ((g.GL_TEXTURE_MIN_FILTER, g.GL_NEAREST), (g.GL_TEXTURE_MAG_FILTER, g.GL_NEAREST),
                         (g.GL_TEXTURE_WRAP_S, g.GL_CLAMP_TO_EDGE), (g.GL_TEXTURE_WRAP_T, g.GL_CLAMP_TO_EDGE)):
                g.glTexParameteri(g.GL_TEXTURE_2D, a, b)

    def delete(self):
        for b in self.blocks.values():
            b.delete()
        if self.gone is not None:
            g.glDeleteTextures(1, [self.gone])


class PlanetView:
    """One planet (see the module doc)."""

    MOST = 1500  # patches kept
    A_FRAME = 10  # handed to the GPU at once

    def __init__(self, planet, body, ground=None):
        andopy_noise.use()
        self.planet, self.body = planet, body
        self.ground = ground or worldground.Ground(planet)
        beta, haze, thin = AIR.get(planet.kind, ((0, 0, 0), 0.0, 0.0))
        self.lamps = ()
        self.shade = None  # the hifi_view.View with the shadows of what stands on it
        self.air, self.thin = tuple(b * 1e-3 for b in beta) + (haze * 1e-3,), thin if body.air else 0.0
        self.patches, self.made, self.asked = {}, queue.Queue(), set()
        self.wanted, self.want, self.tick, self.stop = [], threading.Condition(), 0, False
        self.leaves, self.shown, self.eye = set(), [], None
        self.there, self.sink = ([], None, None), 0.0  # (sink: metres too low it's drawn: under a floor)
        self.stale, self.flats = set(), len(self.ground.changes)
        self.cover = self._covered = None
        self.mist = (0.0, 0.0, 0.0, 0.0)
        self.hollows = ()  # (rooms the sea's kept out of: 4x4s, from the picture to a box of -1 to 1)
        self.delfs, self.dug = [], {}  # (an outland.Outland's delfs: what's been dug; and that, on the GPU)
        self.seen, self.dry = 0.0, False  # (how high the eye is; dry: it's in a cave or a room, whatever the height)
        for _ in range(2 if helped() else 1):
            threading.Thread(target=self._make, daemon=True).start()
        liquid = self.ground.liquid
        from procibattle import landing
        self.deep = tuple(c / 255.0 for c in landing.LIQUID_COLOURS.get(liquid, (20, 60, 100)))
        self.burning = liquid == "lava"

    # ------------------------------------------------------------------ making patches
    def _make(self):
        from andopy_gui.maker import cosmos_make
        helper = None                                           # (another process does it, on a PC)
        while True:
            with self.want:
                while not self.wanted and not self.stop:
                    if not self.want.wait(8.0) and helper is not None:
                        helper = helper.close()                 # (nothing's been wanted for a while)
                if self.stop:
                    if helper is not None:
                        helper.close()
                    return
                key = self.wanted.pop(0)
                self.asked.add(key)
            if helper is None and helped():
                helper = cosmos_make.Helper()
            flats = len(self.ground.changes)
            got = helper.patch(self.ground, key) if helper is not None else None
            self.made.put((key, got if got is not None else self.ground.arrays(key), flats))

    def close(self):
        with self.want:
            self.stop = True
            self.want.notify_all()

    def cleared(self):
        """The ground has changed (Ground.flat): the patches it touches are made afresh, and drawn as they were until
        then. (It's found out by itself, in the next frame.)"""
        new, self.flats = self.ground.changes[self.flats:], len(self.ground.changes)
        self.stale |= {k for k, p in self.patches.items() if self._touched(p, new)}

    def _touched(self, p, flats):
        cell = p.size / self.ground.n  # (what's smaller than that doesn't show in it)
        return any(cell < r * 2.0 and float(np.linalg.norm(p.origin - np.asarray(at, float) * (self.ground.R + high)))
                   < p.radius + r + 60.0 for at, r, high in flats)

    def take(self, most=None):
        """What the thread has made goes to the GPU."""
        for _ in range(most or self.A_FRAME):
            try:
                key, a, flats = self.made.get_nowait()
            except queue.Empty:
                return
            self.asked.discard(key)
            p = _Patch(a)
            if self._touched(p, self.ground.changes[flats:]):     # (it's from before something was built there)
                p.delete()
                continue
            if key in self.patches:
                self.patches[key].delete()
            self.patches[key] = p
            self.stale.discard(key)

    def sight(self, look):
        return self.body.sight(look.at)

    def follow(self, look):
        """Finds what's to be seen from here, and asks for what isn't there yet."""
        self.tick += 1
        s = self.sight(look)
        self.eye, self.scale, self.middle = np.asarray(s["eye"]), s["scale"], np.asarray(s["middle"])
        self.angle, self.seen = s["angle"], s["seen"]
        self.take()
        moved = 0.02 * max(20.0, self.seen)
        if self.leaves and np.linalg.norm(self.eye - self._from) < moved:
            leaves = self.leaves
        else:
            leaves = self.leaves = set(self.ground.select(self.eye))
            self._from = self.eye
            self.inner = set()  # what splits
            for f, lv, i, j in leaves:
                while lv:
                    f, lv, i, j = f, lv - 1, i >> 1, j >> 1
                    if (f, lv, i, j) in self.inner:
                        break
                    self.inner.add((f, lv, i, j))
        self.shown, missing = [], []
        for f in range(6):
            self._show((f, 0, 0, 0), missing)
        some = [self.patches[key] for key in self.shown]
        for p in some:
            p.used = self.tick
        eye = self.eye + self.eye / np.linalg.norm(self.eye) * self.sink
        self.there = some, np.array([p.origin for p in some]).reshape(-1, 3) - eye, np.array([p.radius for p in some])
        missing.sort(key=lambda k: k[1])
        if len(self.ground.changes) != self.flats:
            self.cleared()
        if self.delfs or self.dug:
            self.dig()
        old = [k for k in self.shown if k in self.stale] if self.stale else []
        with self.want:
            self.wanted = [k for k in dict.fromkeys(old + missing) if k not in self.asked][:400]
            if self.wanted:
                self.want.notify_all()
        if len(self.patches) > self.MOST:
            for k in self.leaves | self.inner:  # (those that wait for their neighbours are wanted as well)
                if k in self.patches:
                    self.patches[k].used = self.tick
            old = sorted((k for k in self.patches if k[1] > 1), key=lambda k: self.patches[k].used)
            for k in old[:len(self.patches) - self.MOST]:
                if self.patches[k].used < self.tick:
                    self.patches.pop(k).delete()
                    self.stale.discard(k)

    def dig(self, most=0.008):
        """What's been dug near the eye is made, a little a frame (seconds); all of it where you've just come."""
        have = {w.key: w for w in self.delfs}
        for key in [k for k, w in self.dug.items() if have.get(k) is not w.delf]:
            self.dug.pop(key).delete()
        self.holes, now = [], time.perf_counter()
        for key, w in have.items():
            if key not in self.dug:
                self.dug[key] = _Dug(w)
            one, far = self.dug[key], math.dist(key, self.eye)
            one.make(self.eye, now + (most if one.gone is not None or far > 250.0 else 6.0))
            self.holes.append((far, one))
        self.holes.sort(key=lambda h: h[0])
        self.holes = [w for far, w in self.holes if far < 900.0 and w.gone is not None][:2]

    holes = ()

    @property
    def ready(self):
        """How much of what's wanted is there, 0 to 1."""
        have = sum(k in self.patches and k not in self.stale for k in self.leaves)
        return have / max(1, len(self.leaves))

    def _whole(self, key, missing):
        """Whether all that's wanted under a patch is there."""
        if key in self.leaves:
            if key in self.patches:
                return True
            missing.append(key)
            return False
        if key not in self.inner:
            return True  # (past the horizon)
        f, lv, i, j = key
        out = True
        for a in (0, 1):
            for b in (0, 1):
                out = self._whole((f, lv + 1, 2 * i + a, 2 * j + b), missing) and out
        return out

    def _show(self, key, missing):
        """Puts together what's drawn: the patches wanted, or the coarser one they are a part of until all are there."""
        if key in self.leaves:
            if key in self.patches:
                self.shown.append(key)
            else:
                missing.append(key)
            return
        if key not in self.inner:
            return
        f, lv, i, j = key
        kids = [(f, lv + 1, 2 * i + a, 2 * j + b) for a in (0, 1) for b in (0, 1)]
        kids = [k for k in kids if k in self.leaves or k in self.inner]
        there = all(k in self.patches for k in kids)
        if not there and key in self.patches:
            self.shown.append(key)
            missing.extend(k for k in kids if k not in self.patches)
            return
        if not there and lv < 2:
            missing.append(key)
        for k in kids:
            if k in self.inner and k not in self.patches:
                missing.append(k)
            self._show(k, missing)

    # ------------------------------------------------------------------ drawing
    def _misty(self, look):
        """In a cloud: its colour, and how thick it is there."""
        k = self.cloud_at(look)
        if k > 0.0:
            sun, sky = self.daylight(look)
            up = (self.seen - self.BASE) / self.DEEP
            self.mist = (*np.clip(sun * (0.30 + 0.30 * up) + sky * 0.95, 0.0, 0.92).tolist(), k / 110.0)
        else:
            self.mist = (0.0, 0.0, 0.0, 0.0)

    def _air(self, s, look, deep=False):
        """Sets a shader's air. deep: as deep as it's drawn round the planet from up here (thicker)."""
        s.set("mist", self.mist)
        s.set("middle", self.middle / self.scale)
        s.set("ground", self.ground.R)
        k = thicker(self.seen, self.ground.R) if deep else 1.0
        s.set("air", tuple(c / k for c in self.air))
        s.set("thin", self.thin * k)
        s.set("sun", look.sun)
        s.set("sunlight", tuple(c * 2.6 for c in look.colour))
        s.set("under", self.under)
        s.set("murk", tuple(max(0.02, c)**2.2 for c in self.deep))

    @property
    def under(self):
        """How far under water the eye is (metres), or 0."""
        return max(0.0, -float(self.seen)) if self.ground.sea and not self.dry else 0.0

    def draw(self, look, near=0.3, far=1e12, sea=None):
        """The ground and the sea between two distances from the eye (metres as they're drawn), with a depth range of
        their own: draw the far part first, clear the depth, then the near part, and what stands on it. sea: from where
        to where the sea's drawn, if not all of that (it can be seen through: where two parts lap, it'd be there
        twice)."""
        turned = _turning(self.body)
        sides = look.sides() @ turned[:3, :3]                   # (in the planet's axes)
        todo, t = [], math.tan(math.radians(look.fov / 2))
        corner = math.sqrt(1.0 + t * t * (1.0 + look.aspect ** 2))  # (depth is ahead; distance, to the corners too)
        some, off, r = self.there
        if some:
            d = np.sqrt((off * off).sum(1))
            ok = ((d - r) * self.scale <= far * corner) & ((d + r) * self.scale >= near) & (off @ sides.T >= -r[:, None]
                                                                                            ).all(1)
            todo = [(float(d[i]), some[i], off[i]) for i in np.nonzero(ok)[0]]
        if not todo:
            return 0
        todo.sort(key=lambda t: t[0])
        proj = look.projection(near, far)
        pics = _shared("pictures", _pictures)
        for which in ("ground", "sea"):
            some = todo if which == "ground" else [t for t in todo if t[1].sea is not None]
            if not some:
                continue
            fs = _GROUND_FS if which == "ground" else _SEA_FS
            s = _shared(which, lambda: scene.Shader(_GROUND_VS, fs)).use()
            self._air(s, look)
            for i, (q, c, reach) in enumerate(self.lamps[:8] if which == "ground" else ()):
                s.set(f"lamp_at[{i}]", tuple(map(float, q)) + (float(reach),))
                s.set(f"lamp[{i}]", tuple(map(float, c)))
            if which == "ground":
                s.set("lamps", len(self.lamps[:8]))
                s.set("scale", self.scale)
                if self.shade is not None:
                    self.shade.shade(s, 4)
                else:
                    s.set("shadowy", 0.0)
                    s.set("dark", 4)
            s.set("view", look.view)
            s.set("projection", proj)
            s.set("turned", turned)
            s.set("size", self.scale)
            g.glEnable(g.GL_DEPTH_TEST)
            g.glEnable(g.GL_CULL_FACE)
            g.glCullFace(g.GL_BACK)
            if which == "sea" and self.under:
                g.glDisable(g.GL_CULL_FACE)
            if which == "ground":
                for k, name in enumerate(("grass", "sand", "rock", "snow")):
                    pics[k].bind(k)
                    s.set(name, k)
                low = self.eye + self.eye / np.linalg.norm(self.eye) * self.sink
                for k, w in enumerate(self.holes):
                    m = np.eye(4)
                    m[:3, :3], m[:3, 3] = w.delf.F.T, w.delf.inn(low)[0]
                    s.set(f"pit[{k}]", m.astype(np.float32))
                    g.glActiveTexture(g.GL_TEXTURE0 + 6 + k)
                    g.glBindTexture(g.GL_TEXTURE_2D, w.gone)
                s.set("gone0", 6)
                s.set("gone1", 7)
                s.set("pits", len(self.holes))
            else:
                s.set("deep", self.deep)
                s.set("burning", 1.0 if self.burning else 0.0)
                s.set("time", look.time % 3600.0)
                s.set("part", sea or (near, far))
                s.set("hollows", len(self.hollows[:8]))
                for k, m in enumerate(self.hollows[:8]):
                    s.set(f"hollow[{k}]", (m @ np.diag((self.scale, ) * 3 + (1.0, ))).astype(np.float32))
                g.glEnable(g.GL_BLEND)
                g.glBlendFunc(g.GL_SRC_ALPHA, g.GL_ONE_MINUS_SRC_ALPHA)
            for _, p, off in some:
                s.set("offset", off)
                s.set("tiles", np.mod(p.origin, 1536.0))
                s.set("sliding", self.ground.morph(p.size))
                (p.mesh if which == "ground" else p.sea).draw()
            if which == "ground" and self.holes:
                s.set("pits", 0)
                s.set("sliding", (1e6, 2e6))
                for w in self.holes:
                    for p in w.blocks.values():
                        off = p.origin - low
                        d = float(np.linalg.norm(off))
                        if (d - p.radius) * self.scale > far * corner or (d + p.radius) * self.scale < near or (
                                sides @ off < -p.radius).any():
                            continue
                        s.set("offset", off)
                        s.set("tiles", np.mod(p.origin, 1536.0))
                        p.mesh.draw()
        g.glDisable(g.GL_BLEND)
        g.glDisable(g.GL_CULL_FACE)
        g.glActiveTexture(g.GL_TEXTURE0)
        return len(todo)

    SPLIT = 3000.0  # where the far part of a scene ends and the middle begins (metres)
    CLOSE = 120.0  # and the middle, and the near part begins

    def scene(self, look, things=None, near=0.15, ball=None):
        """All of it, in three parts, far to near, each with the whole of the depth range to itself. things(near, far)
        draws whatever else is there, with those as the camera's; ball: the planet's Ball, to fade over it from afar."""
        low = self.under_clouds
        self._misty(look)
        if low and not self.under:
            self.clouds(look)
        far = self.SPLIT * 0.98, 4.0e8  # (the same for the ground and for what's on it, or they don't meet)
        self.draw(look, *far, (self.SPLIT, 1e12))
        over = ball.over(look) if ball is not None else 0.0
        if over > 0.0:
            ball.draw(look, over, limb=False)
        if not low:
            self.clouds(look)
        if things is not None:
            things(*far)
        if self.mist[3] > 0.0:
            s = _shared("mist", lambda: scene.Shader(_ALL_VS, _MIST_FS)).use()
            k = 1.0 - math.exp(-self.mist[3] * self.SPLIT)
            s.set("back", look.back())
            s.set("colour", (*(c * k for c in self.mist[:3]), k))
            self._over(s)
        for a, b, sea in ((self.CLOSE * 0.98, self.SPLIT * 1.02, (self.CLOSE, self.SPLIT)),
                          (near, self.CLOSE * 1.02, (0.0, self.CLOSE))):
            g.glClear(g.GL_DEPTH_BUFFER_BIT)
            self.draw(look, a, b, sea)
            if things is not None:
                things(a, b)

    def clouds(self, look):
        """The clouds, over the ground seen from above or behind it from below (draw them before it then)."""
        k = self.planet.cloud_cover
        if not k or not self.thin:
            return
        if self.cover is None:
            self.cover = scene.Texture(self._cover(), smooth=True, repeat=True, mipmaps=False)
        many = 4 if _platform.on_android() else 7
        s = _shared("clouds", lambda: scene.Shader(_ALL_VS, _CLOUD_FS.replace("SLICES", str(many)))).use()
        self._air(s, look)
        ups = (np.arange(many) + 0.5) / many * self.DEEP + self.BASE
        for name, v in (("back", look.back()), ("turned", _turning(self.body, True)), ("base", self.BASE),
                        ("deep", self.DEEP), ("lower", int((ups < self.seen).sum())), ("time", look.time),
                        ("beams", 0.0 if many < 5 or self.seen > self.BASE else 1.0), ("cover", 0), ("shapes", 1),
                        ("pixel", 2.0 * math.tan(math.radians(look.fov) / 2) / max(1, look.rect[3]))):
            s.set(name, v)
        shapes = _shared("shapes", lambda: scene.Texture(_shapes(), smooth=True, repeat=True))
        self.cover.bind(0)
        shapes.bind(1)
        self._over(s)
        g.glActiveTexture(g.GL_TEXTURE0)

    @staticmethod
    def _over(s):
        """Draws a shader over the whole picture (its colour has been multiplied by its alpha)."""
        g.glDisable(g.GL_DEPTH_TEST)
        g.glDepthMask(False)
        g.glEnable(g.GL_BLEND)
        g.glBlendFunc(g.GL_ONE, g.GL_ONE_MINUS_SRC_ALPHA)
        _screen().draw()
        g.glDisable(g.GL_BLEND)
        g.glDepthMask(True)
        g.glEnable(g.GL_DEPTH_TEST)

    BASE, DEEP = 4700.0, 1700.0  # the clouds' layer: how high up (metres), and how thick

    def _cover(self):
        if self._covered is None:
            self._covered = self.planet.cloud_texture(1024)
        return self._covered

    def cloud_at(self, look):
        """How thick the cloud is where the eye is, 0 to 1 (as _CLOUD_FS has it)."""
        up = (self.seen - self.BASE) / self.DEEP
        if not 0.0 < up < 1.0 or not self.planet.cloud_cover or not self.thin:
            return 0.0
        d = -(_turning(self.body, True)[:3, :3].astype(float) @ self.middle)
        d /= np.linalg.norm(d)
        u, v = math.atan2(d[0], d[2]) / (2 * math.pi) + look.time * 3e-6, math.asin(max(-1.0, min(1.0, d[1]))) / math.pi
        c = clouds.sample(self._cover()[:, :, 3], u + 0.5, v + 0.5)
        w = np.abs(d)**9
        w /= w.sum()
        m = d * self.ground.R + (look.time * 6.0, 0.0, 0.0)

        def shape(k, q, wide):
            p = _shapes()[:, :, k]
            return sum(v * clouds.sample(p, q[i] / wide, q[j] / wide)
                       for v, i, j in zip(w, (2, 0, 0), (1, 2, 1)) if v > 0.01)
        c = c * 1.25 - 0.10 + (shape(0, m, 64000.0) - 0.52) * 1.15 * clouds.smooth(0.02, 0.35, c)
        lean = np.array((0.9, -0.55, 0.7)) * up * self.DEEP
        lumps = 0.62 * shape(1, m + lean, 17000.0) + 0.38 * shape(1, m - lean, 5300.0)
        return clouds.puff(min(1.0, max(0.0, c)), lumps, up)

    @property
    def under_clouds(self):
        return self.seen < self.BASE

    def daylight(self, look):
        """(the sun's light at the eye, the sky's), RGB, as the ground there is lit."""
        n = -self.middle / np.linalg.norm(self.middle)
        r, mu = self.ground.R + max(0.0, self.seen), float(n @ look.sun)
        low = -math.sqrt(max(0.0, 1 - (self.ground.R / r) ** 2))
        up = min(1.0, max(0.0, (mu - low + 0.012) / 0.024))
        sun = np.asarray(look.colour, float) * up
        if self.thin:
            c = math.sqrt(1.5708 * r / self.thin)
            d = self.thin * math.exp(-max(0.0, self.seen) / self.thin) * c / ((c - 1) * max(mu, 0.0) + 1)
            sun = sun * np.exp(-(np.array(self.air[:3]) + self.air[3] * 1.1) * d)
        day = min(1.0, max(0.0, (mu + 0.18) / 0.53))
        day = day * day * (3 - 2 * day)
        thick = math.exp(-max(0.0, self.seen) / self.thin) if self.thin else 0.0
        if self.under:
            day *= 0.10 + 0.90 * math.exp(-self.under / 120.0)
            sun = sun * math.exp(-self.under / 120.0)
        blue = np.array(self.air[:3]) / max(max(self.air[:3]), 1e-12) * 0.45 + 0.4 if self.thin else np.zeros(3)
        return sun, blue * day * thick * 0.55 + 0.05

    def lights(self, look, lights):
        """Sets a procgen Renderer's lights to what they are here."""
        sun, sky = self.daylight(look)
        lights.sun_dir = tuple(-look.sun)
        lights.sun, lights.ambient = tuple(sun * 0.95), tuple(sky)
        lights.fog_far = 0.0
        if self.mist[3] > 0.0:
            lights.fog, lights.fog_near, lights.fog_far = self.mist[:3], 0.0, 1.9 / self.mist[3]
        return lights


class Ball:
    """A planet from far off: a picture of it, with its rings and its air. Gas giants are only ever this. A PlanetView's
    ground takes over from it bit by bit as it's neared (over), so there's no moment when it changes."""

    def __init__(self, planet, body, width=1024, pixels=None):
        """pixels: pictures(planet, width), if they've been made already."""
        self.planet, self.body = planet, body
        beta, haze, thin = AIR.get(planet.kind, ((0.004, 0.009, 0.016), 0.004, 60000.0) if planet.gas
                                   else ((0, 0, 0), 0.0, 0.0))
        k = 0.12 if planet.gas else 1.0
        self.air, self.thin = tuple(b * 1e-3 * k for b in beta) + (haze * 1e-3 * k,), thin if body.air else 0.0
        self.pixels = pixels or self.pictures(planet, width)
        self.tex = None
        r = planet.rings
        self.ring = (r["inner"], r["outer"], r["seed"] % 97 / 9.0, 1.0) if r else (0.0, 0.0, 0.0, 0.0)
        self.ringed = tuple(c / 255.0 for c in r["colour"]) if r else (1.0, 1.0, 1.0)

    @staticmethod
    def pictures(planet, width=1024):
        """Its skin, its lights at night and its clouds."""
        from andopy_gui.maker import cosmos_make
        return cosmos_make.ball(planet, width)

    def over(self, look):
        """How much of the ball shows over the ground: 1 far off, 0 near."""
        if self.planet.gas:
            return 1.0
        x = (self.body.sight(look.at)["seen"] / self.body.true - 0.8) / 2.7
        x = min(1.0, max(0.0, x))
        return x * x * (3 - 2 * x)

    def draw(self, look, solid=None, limb=True):
        """solid: how much of it shows (over(look) with a PlanetView's ground under it; None: all, with its clouds).
        limb: draw its air too (not when Sky does)."""
        s = self.body.sight(look.at)
        middle, size = np.asarray(s["middle"]) / s["scale"], self.body.true
        far = float(np.linalg.norm(middle))
        k = 1.0 if self.planet.gas else thicker(far - size, size)
        thin, air = self.thin * k, tuple(c / k for c in self.air)
        wide = size * max(1.05 + 9 * thin / size, self.ring[1])
        c = look.view[:3, :3] @ middle
        if far > wide and -c[2] < -wide:
            return False
        if self.tex is None:
            self.tex = [scene.Texture(p, smooth=True, repeat=True) for p in self.pixels]
        sh = _shared("ball", lambda: scene.Shader(_ALL_VS, _BALL_FS)).use()
        for name, v in (("middle", middle), ("ground", size), ("air", self.air), ("thin", self.thin),
                        ("sun", look.sun), ("sunlight", tuple(c * 2.6 for c in look.colour)), ("back", look.back()),
                        ("turned", _turning(self.body, True)), ("solid", 1.0 if solid is None else solid),
                        ("limb", 0.0), ("ring", self.ring), ("ringed", self.ringed),
                        ("skin", 0), ("night", 1), ("cover", 2),
                        ("cloudy", 1.0 if solid is None else 0.0)):
            sh.set(name, v)
        for k in (2, 1, 0):
            self.tex[k].bind(k)
        box = self._box(look, c, wide)
        if box:
            g.glEnable(g.GL_SCISSOR_TEST)
            g.glScissor(*box)
        g.glDisable(g.GL_DEPTH_TEST)
        g.glDepthMask(False)
        g.glEnable(g.GL_BLEND)
        g.glBlendFunc(g.GL_ONE, g.GL_ONE_MINUS_SRC_ALPHA)
        _screen().draw()
        if limb and thin > 0.0:
            for name, v in (("air", air), ("thin", thin), ("limb", 1.0)):
                sh.set(name, v)
            _screen().draw()
        g.glDisable(g.GL_BLEND)
        g.glDepthMask(True)
        g.glEnable(g.GL_DEPTH_TEST)
        if box:
            g.glDisable(g.GL_SCISSOR_TEST)
        return True

    @staticmethod
    def _box(look, c, wide):
        """The part of the screen it can be in, or None for all of it."""
        z = -c[2]
        if z < wide * 1.5:
            return None
        t = 1.0 / math.tan(math.radians(look.fov) / 2)
        x, y, w, h = look.rect
        r = wide / (z - wide) * t * 0.5 * h + 3
        px, py = x + w / 2 + c[0] / z * t * h / 2, y + h / 2 + c[1] / z * t * h / 2
        a, b = max(x, int(px - r)), max(y, int(py - r))
        return a, b, max(0, min(x + w, int(px + r)) - a), max(0, min(y + h, int(py + r)) - b)


class Sky:
    """The stars behind everything, the sun, and the air of the planet one's near."""

    def __init__(self, sky, width=2048):
        """sky: a space.SpaceSky, or its (panorama(), points()): the clouds of light, and the stars before them."""
        if not isinstance(sky, tuple):
            sky = sky.panorama(width, False), sky.points(2048, 2.5)
        self.pixels, self.points = sky
        self.stars = self.dots = None

    def _dots(self, look):
        """The stars: ways and no places, so that both eyes have them where they are."""
        if self.dots is None:
            self.dots, buffer = g.glGenVertexArrays(1), g.glGenBuffers(1)
            a = np.array(self.points, np.float32)
            a[:, 2] *= -1.0                              # (as _SKY_FS lays the picture out)
            a[:, 3:] /= 255.0
            g.glBindVertexArray(self.dots)
            g.glBindBuffer(g.GL_ARRAY_BUFFER, buffer)
            g.glBufferData(g.GL_ARRAY_BUFFER, a, g.GL_STATIC_DRAW)
            for loc in (0, 1):
                g.glEnableVertexAttribArray(loc)
                g.glVertexAttribPointer(loc, 3, g.GL_FLOAT, g.GL_FALSE, 24, 12 * loc)
        s = _shared("stars", lambda: scene.Shader(_STARS_VS, _STARS_FS)).use()
        s.set("view", look.view)
        s.set("projection", look.projection(1.0, 1e7))
        g.glEnable(g.GL_BLEND)
        g.glBlendFunc(g.GL_ONE, g.GL_ONE)
        g.glBindVertexArray(self.dots)
        g.glDrawArrays(g.GL_POINTS, 0, len(self.points))
        g.glBindVertexArray(0)

    def draw(self, look, planet=None):
        """Goes first: it covers the whole picture."""
        g.glDepthMask(True)
        g.glClearColor(0.0, 0.0, 0.0, 1.0)
        g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
        g.glDisable(g.GL_DEPTH_TEST)
        g.glDepthMask(False)
        self._dots(look)
        if self.stars is None:
            self.stars = scene.Texture(self.pixels, smooth=True, repeat=True, mipmaps=False)
        s = _shared("sky", lambda: scene.Shader(_ALL_VS, _SKY_FS)).use()
        s.set("back", look.back())
        s.set("disc", math.cos(look.disc))
        s.set("clock", look.time % 3600.0)
        s.set("shown", 1.0 if planet is not None else 0.0)
        if planet is not None:
            planet._air(s, look, True)
        else:
            s.set("thin", 0.0)
            s.set("under", 0.0)
            s.set("sun", look.sun)
            s.set("sunlight", tuple(c * 2.6 for c in look.colour))
        self.stars.bind(0)
        s.set("stars", 0)
        g.glBlendFuncSeparate(g.GL_ONE, g.GL_SRC_ALPHA, g.GL_ZERO, g.GL_ONE)   # (as much of them as gets through)
        _screen().draw()
        g.glDisable(g.GL_BLEND)
        g.glDepthMask(True)
        g.glEnable(g.GL_DEPTH_TEST)
