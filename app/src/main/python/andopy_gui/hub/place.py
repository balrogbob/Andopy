"""The hub as it's seen: its house (hub.house) on the GPU, with what shines in it: a portal's picture deep in its arch
and the veil before it, its sign, the sky over the dome, the fire, the mist and the mirror.

    place = Place(house, detail=1.0)
    for share in place.make(): ...            # makes it, bit by bit
    place.signs(worlds)                       # what's behind each arch: [World or None]
    place.draw(camera, frame, eye, time)      # camera: at (0, 0, 0), looking along the house's axes
"""
import colorsys
import math
import os
import zlib

import numpy as np

from andopy_gui import scene
from andopy_gui.gl import gles as g
from andopy_gui.hub import house as H
from andopy_gui.maker import hifi_view, planet_view
from procibattle import fonts, pngio
from procibattle.hifi.geo import place

SKY, GROUND = (0.62, 0.60, 0.62), (0.36, 0.31, 0.27)     # the light there is everywhere
BRIGHT = 5.0                                             # and how much more of it the house's lamps give
MOON = (0.30, 0.75, -0.45)

_VS = """#version 300 es
precision highp float;
layout(location = 0) in vec3 position;
layout(location = 2) in vec2 uv;
uniform mat4 view, projection, model;
out vec3 v_at;
out vec2 v_uv, v_on;
void main() {
    vec4 p = model * vec4(position, 1.0);
    v_at = p.xyz;
    v_uv = uv;
    v_on = position.xy;
    gl_Position = projection * view * p;
}
"""
_FS = """#version 300 es
precision highp float;
in vec3 v_at;
in vec2 v_uv, v_on;
uniform sampler2D picture;
uniform float has, time, seed, near, shade;
uniform vec3 colour, tint;
out vec4 frag;
float rnd(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5453); }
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
_PARTS = {
    # a world, as it was last seen, on a bow of light deep in the arch; or clouds of its own colour
    "world": """
void main() {
    if (length(vec2(v_on.x, max(0.0, v_on.y - T + W * 0.5))) > W * 0.5 + 0.27) discard;      // (behind the stones)
    vec2 q = v_uv;
    vec3 c;
    if (has > 0.5) {
        q = clamp(q + 0.004 * vec2(sin(q.y * 9.0 + time * 0.7), cos(q.x * 8.0 - time * 0.6)), 0.004, 0.996);
        c = texture(picture, q).rgb * 1.12;
    } else {
        vec2 p = (q - 0.5) * vec2(3.0, 2.2) + seed;
        float a = cloud(p * 1.6 + vec2(time * 0.03, -time * 0.05)), b = cloud(p * 3.1 + a * 2.2 - time * 0.04);
        c = mix(tint * 0.10, tint, smoothstep(0.25, 0.75, a)) + colour * pow(b, 3.0) * 2.0;
        float star = rnd(floor(p * 46.0));
        c += step(0.994, star) * (0.5 + 0.5 * sin(time * 2.0 + star * 900.0)) * vec3(1.0, 0.95, 0.85);
    }
    float side = smoothstep(0.0, 0.10, v_uv.x) * smoothstep(1.0, 0.90, v_uv.x);
    frag = vec4(c * (0.35 + 0.65 * side) * shade, 1.0);
}
""",
    # its floor: the picture's foot, blurred, that fades into the dark of the sill
    "floor": """
void main() {
    vec3 c = has > 0.5 ? textureLod(picture, vec2(clamp(v_uv.x, 0.05, 0.95), 0.06), 4.5).rgb : tint * 0.55;
    frag = vec4(c * (0.12 + 0.75 * v_uv.y) * shade, 1.0);
}
""",
    # the veil: ripples over the opening, brighter at its edge, and where somebody comes near
    "veil": """
void main() {
    vec2 p = v_on;
    float r = W * 0.5, top = T - r;
    float e = p.y > top ? r - length(p - vec2(0.0, top)) : r - abs(p.x);
    if (e < 0.0) discard;
    float n = cloud(p * 3.0 + vec2(sin(time * 0.31) * 2.0, -time * 0.35) + seed);
    float line = pow(1.0 - abs(2.0 * fract(n * 3.0 + time * 0.08) - 1.0), 7.0);
    float edge = exp(-e * 9.0), foot = exp(-p.y * 5.0) * 0.6;
    float a = clamp(edge * 0.85 + foot * 0.4 + line * (0.10 + 0.35 * near) + 0.05 + 0.10 * near, 0.0, 0.92);
    frag = vec4(mix(colour, vec3(1.0), line * 0.4 + edge * 0.35) * (0.8 + 0.5 * near), a * shade);
}
""",
    "sign": """
void main() {
    vec4 t = texture(picture, v_uv);
    frag = vec4(t.rgb * colour, t.a);
}
""",
    # dusk over the dome, from under it
    "sky": """
void main() {
    vec3 d = normalize(v_at);
    vec3 e = abs(d);
    vec3 c = mix(vec3(0.34, 0.22, 0.26), vec3(0.030, 0.045, 0.115), smoothstep(0.0, 0.75, e.y));
    vec2 q = d.xz / (e.y + 0.35) * 2.0;
    c += vec3(0.16, 0.12, 0.20) * pow(cloud(q * 1.3 + 3.0), 2.0);
    // the stars are on a cube's six sides: as many whichever way you look
    vec2 s = e.x > e.y && e.x > e.z ? d.yz / e.x : e.y > e.z ? d.zx / e.y : d.xy / e.z;
    float side = e.x > e.y && e.x > e.z ? sign(d.x) : e.y > e.z ? 3.0 + sign(d.y) : 6.0 + sign(d.z);
    s = s * 34.0;
    float w = clamp(fwidth(s.x) + fwidth(s.y), 0.10, 0.45);
    vec2 i = floor(s);
    float k = rnd(i + side * 71.0);
    vec2 o = vec2(rnd(i + 7.0), rnd(i + 19.0)) * 0.6 + 0.2 - fract(s);
    c += step(0.955, k) * smoothstep(w * 0.8, 0.0, length(o)) * (0.35 + 22.0 * (k - 0.955)) * vec3(0.95, 0.95, 1.0);
    frag = vec4(c, 1.0);
}
""",
    # mist in a doorway: thick, and it moves
    "mist": """
void main() {
    float n = cloud(v_on * 1.5 + vec2(time * 0.10, -time * 0.16)), m = cloud(v_on * 3.2 - vec2(time * 0.14, n * 1.5));
    float a = clamp(0.62 + 0.55 * m - 0.10 * v_on.y + 0.2 * near, 0.0, 1.0);
    frag = vec4(colour * (0.55 + 0.75 * n), a * shade);
}
""",
    # the armoury's: nothing but mist, all round
    "haze": """
void main() {
    vec3 d = normalize(v_at);
    float n = cloud(d.xz / (abs(d.y) + 0.45) * 1.6 + vec2(time * 0.012, 0.0));
    vec3 c = mix(vec3(0.62, 0.64, 0.84), vec3(0.15, 0.15, 0.34), smoothstep(0.02, 0.85, d.y + 0.25 * (n - 0.5)));
    frag = vec4(c * (0.86 + 0.28 * n) * shade, 1.0);
}
""",
    # and what lies over the ground there, but for the floor's middle
    "shroud": """
void main() {
    vec2 p = (v_uv - 0.5) * 120.0;
    float r = length(p), n = cloud(p * 0.55 + vec2(time * 0.09, time * 0.05));
    float a = smoothstep(4.3, 7.5, r + (n - 0.5) * 3.0);
    vec3 c = mix(vec3(0.44, 0.45, 0.68), vec3(0.62, 0.64, 0.84), smoothstep(6.0, 34.0, r));
    frag = vec4(c * (0.80 + 0.4 * n * smoothstep(40.0, 10.0, r) + 0.2 * smoothstep(10.0, 40.0, r) * 0.7), a * 0.97);
    frag.rgb *= shade;
}
""",
    "fire": """
void main() {
    vec2 p = v_uv * vec2(3.0, 2.0);
    float n = cloud(p * vec2(1.6, 1.1) - vec2(0.0, time * 1.9)), x = abs(v_uv.x - 0.5) * 2.0;
    float a = smoothstep(0.0, 0.5, n * 1.35 - v_uv.y * 0.95 - x * x * 0.8 + 0.22);
    vec3 c = mix(vec3(1.0, 0.22, 0.03), vec3(1.0, 0.85, 0.45), smoothstep(0.35, 0.95, a * (1.15 - v_uv.y)));
    frag = vec4(c * 1.3, a);
}
"""
}
# the lights on the desk (lights.py), that all show the same. seed: which way; tint: the eye, from the desk's middle
_LIGHT = """
vec3 hue(float h) { return clamp(abs(fract(h + vec3(0.0, 2.0, 1.0) / 3.0) * 6.0 - 3.0) - 1.0, 0.0, 1.0); }
vec3 light() {
    vec3 p = v_at + tint;
    int way = int(seed + 0.5);
    if (way == 1) return colour;
    if (way == 2) return hue(p.z * 0.95 - p.x * 0.25 + p.y * 0.5 - time * 0.16);
    if (way == 3) return hue(time * 0.06);
    if (way == 4) return hue(floor(time / 4.0) * 0.2857) * (0.07 + 0.93 * pow(sin(3.14159 * fract(time / 4.0)), 2.0));
    if (way == 5) {
        float a = smoothstep(0.25, 0.70, cloud(vec2(p.z * 3.0 + time * 0.16, p.x * 2.0 + p.y * 2.0 - time * 0.11)));
        return a < 0.5 ? mix(vec3(0.05, 1.0, 0.35), vec3(0.0, 0.65, 1.0), a * 2.0) :
                         mix(vec3(0.0, 0.65, 1.0), vec3(0.70, 0.12, 1.0), a * 2.0 - 1.0);
    }
    return vec3(0.0);
}
"""
_PARTS.update({
    # another program's window, blue first and its top first. tint: how much of the screen it has, each way;
    # colour: where a hand points at it, and how wide it is for its height
    "tv": """
void main() {
    vec2 p = (vec2(v_uv.x, 1.0 - v_uv.y) - 0.5) / tint.xy + 0.5;
    vec3 c = vec3(0.012, 0.013, 0.016);
    if (has > 0.5 && p.x >= 0.0 && p.x <= 1.0 && p.y >= 0.0 && p.y <= 1.0) c = texture(picture, p).bgr;
    float d = length((p - colour.xy) * vec2(colour.z, 1.0));
    c = mix(c, vec3(1.0), smoothstep(0.0110, 0.0090, d));
    c = mix(c, vec3(0.45, 0.20, 0.75), smoothstep(0.0075, 0.0055, d));
    frag = vec4(c, 1.0);
}
""",
    "picture": """
void main() { frag = vec4(texture(picture, v_uv).rgb * shade, 1.0); }
""",
    # an arcade cabinet's glass: it bulges a little, and its corners are round. seed: whether its picture's top is first
    "crt": """
void main() {
    vec2 q = v_uv * 2.0 - 1.0;
    q *= 1.0 + 0.028 * q.yx * q.yx;
    vec2 p = q * 0.5 + 0.5, e = max(vec2(0.0), abs(q) - vec2(0.93, 0.907));
    float in_ = 1.0 - smoothstep(0.055, 0.075, length(e * vec2(1.0, 0.75)));
    vec3 c = texture(picture, p).rgb * 1.10;
    c *= 1.0 - 0.18 * dot(q * q, q * q) * 0.5;
    float sheen = smoothstep(0.55, 0.0, length(v_uv - vec2(0.20, 0.95)));
    frag = vec4(mix(vec3(0.012, 0.013, 0.016), c, in_) + vec3(0.030, 0.034, 0.040) * sheen, 1.0);
}
""",
    # (v_uv: how solid it is, and how bright)
    "lit": _LIGHT + """
void main() {
    vec3 c = light();
    frag = vec4(vec3(0.030, 0.033, 0.038) + mix(c, vec3(dot(c, vec3(0.4))), 0.10) * v_uv.y, v_uv.x);
}
""",
    # a letter's light shines through it, and some gets out between the keys. The picture's alpha: where letters are
    "keys": _LIGHT + """
void main() {
    vec4 t = texture(picture, v_uv);
    vec3 c = light();
    float gap = smoothstep(0.17, 0.08, t.b);
    frag = vec4(seed < 0.5 ? t.rgb : mix(t.rgb * 0.8 + c * mix(0.025, 0.34, gap), c * 0.90 + 0.12, t.a), 1.0);
}
""",
    "name": _LIGHT + """
void main() { frag = vec4(seed < 0.5 ? vec3(0.55) : light() * 0.9 + 0.12, texture(picture, v_uv).a); }
""",
    # clear glass: a sheen across it, more where it's seen from the side
    "pane": """
void main() {
    float sheen = smoothstep(0.10, 0.0, abs(fract((v_uv.x + v_uv.y * 0.6) * 1.1 + 0.15) - 0.5) - 0.08);
    frag = vec4(0.55, 0.64, 0.70, 0.035 + 0.05 * sheen);
}
"""
})


class Glow:
    """The shaders of what shines by itself."""

    def __init__(self):
        head = _FS + f"const float W = {H.PORTAL[0]:.3f}, T = {H.PORTAL[1]:.3f};\n"
        self.shaders = {k: scene.Shader(_VS, head + v) for k, v in _PARTS.items()}

    def begin(self, look, near=0.05, far=200.0):
        self.view, self.proj = look.view, look.projection(near, far)

    def draw(self, kind, mesh, m, texture=None, clear=False, **how):
        s = self.shaders[kind].use()
        s.set("view", self.view)
        s.set("projection", self.proj)
        s.set("model", np.asarray(m, np.float32))
        for k, v in {"has": 1.0 if texture is not None else 0.0, "shade": 1.0, "near": 0.0, "seed": 0.0, "time": 0.0,
                     "colour": (1.0, 1.0, 1.0), "tint": (0.4, 0.4, 0.5), **how}.items():
            s.set(k, v)
        s.set("picture", 0)
        g.glActiveTexture(g.GL_TEXTURE0)
        g.glBindTexture(g.GL_TEXTURE_2D, texture.id if texture is not None else 0)
        g.glEnable(g.GL_DEPTH_TEST)
        g.glDisable(g.GL_CULL_FACE)
        if clear:
            g.glEnable(g.GL_BLEND)
            g.glBlendFunc(g.GL_SRC_ALPHA, g.GL_ONE_MINUS_SRC_ALPHA)
            g.glDepthMask(False)
        mesh.draw()
        if clear:
            g.glDisable(g.GL_BLEND)
            g.glDepthMask(True)


def quad(w, h, y=0.0):
    """A mesh in the xy plane that faces +z: its foot's middle at (0, y)."""
    return scene.Mesh([(-w / 2, y, 0), (w / 2, y, 0), (w / 2, y + h, 0), (-w / 2, y + h, 0)], None,
                      [(0, 0), (1, 0), (1, 1), (0, 1)], None, [0, 1, 2, 0, 2, 3])


def _bow():
    """What a portal's picture is on: bent round the back of its niche."""
    n, pos, uv, idx = 16, [], [], []
    for i in range(n + 1):
        u = i / n
        a = math.radians(84.0 * (2 * u - 1))
        for v in (0, 1):
            pos.append((math.sin(a) * 0.795, -0.02 + v * (H.PORTAL[1] + 0.05), 0.06 - math.cos(a) * 0.95))
            uv.append((u, v))
        if i:
            k = 2 * i
            idx += [k - 2, k, k + 1, k - 2, k + 1, k - 1]
    return scene.Mesh(pos, None, uv, None, idx)


def colours(name):
    """A world's own two colours: its veil's, and its clouds'."""
    h = zlib.crc32(name.encode()) % 997 / 997.0
    return colorsys.hsv_to_rgb(h, 0.42, 1.0), colorsys.hsv_to_rgb((h + 0.07) % 1.0, 0.72, 0.55)


_fonts = {}


def lettered(text, wide, high, colour=(255, 226, 166), style="serif", most=None):
    """Words on nothing, in the middle of a picture so many pixels wide and high: one line, or two if they're long."""
    lines = [text]
    if len(text) > 24:
        at = min((abs(i - len(text) / 2), i) for i, c in enumerate(text) if c == " ")[1] if " " in text else 0
        if at:
            lines = [text[:at], text[at + 1:]]
    size = most or int(high * 0.62)
    size = int(size / (1.0 if len(lines) == 1 else 1.95))
    while True:
        f = _fonts.get((style, size)) or _fonts.setdefault((style, size), fonts.font(style, size=size))
        rows = [f.render(q, colour) for q in lines]
        if max(r.shape[1] for r in rows) <= wide - 12 or size <= 8:
            break
        size = max(8, int(size * min(0.94, (wide - 12) / max(r.shape[1] for r in rows))))
    out = np.zeros((high, wide, 4), np.uint8)
    out[..., :3] = colour
    step = int(size * 1.55)
    top = (high - step * (len(rows) - 1) - rows[0].shape[0]) // 2 + int(size * 0.12)
    for i, r in enumerate(rows):
        y, x = max(0, top + i * step), max(0, (wide - r.shape[1]) // 2)
        r = r[:high - y, :wide - x]
        part = out[y:y + r.shape[0], x:x + r.shape[1]]
        part[...] = np.maximum(part, r)
    return out


CUT = {"gallery": (100.0, 100.0, 6.0), "fun": (8.0, 3.65, 8.0)}      # metres: how big a piece of a room is


def _cut(a, step=(100.0, 100.0, 100.0)):
    """A model's arrays in pieces, so that each has the lamps near it."""
    idx = a["idx"]
    k = np.floor((a["pos"][idx].mean(1) - a["pos"].min(0)) / step).astype(int) @ (1, 100, 10000)
    for n in np.unique(k):
        part = idx[k == n]
        used, new = np.unique(part, return_inverse=True)
        yield dict({q: v[used] for q, v in a.items() if q != "idx"}, idx=new.reshape(-1, 3))


class Place:
    """See the module's doc."""

    def __init__(self, house, detail=1.0):
        self.house, self.detail = house, detail
        self.lamps = [(np.array(p, float), np.array(c, float) * BRIGHT, r) for p, c, r in house.lamps]
        self.rooms, self.things = [], []                 # [(Thing, room)]; and what else is in the picture this frame
        self.worlds, self.pictures, self.boards = [], {}, {}
        self.here = None                                 # the World behind the study's portal
        self.view = self.glow = None

    def make(self):
        """Puts it on the GPU. Yields how far it is, 0 to 1."""
        self.view, self.glow = hifi_view.View(self.detail), Glow()
        parts = self.house.parts
        for i, (room, solid) in enumerate(parts.items()):
            for a in _cut(solid.arrays(), CUT.get(room, (100.0, 100.0, 100.0))):
                self.rooms.append((hifi_view.Thing(a), room))
            yield (i + 1) / (len(parts) + 1)
        self.dome = hifi_view.Thing(self.house.dome.arrays())
        self.frame = hifi_view.Thing(H.portal_frame().arrays())
        self.bow, self.sign = _bow(), quad(H.SIGN[0], H.SIGN[1], H.SIGN[2] - H.SIGN[1] / 2)
        w, h = H.PORTAL
        self.veil, self.flame = quad(w, h), quad(0.9, 0.62)
        self.sill = scene.Mesh([(-0.79, 0, -0.9), (0.79, 0, -0.9), (0.79, 0, 0.1), (-0.79, 0, 0.1)], None,
                               [(0, 1), (1, 1), (1, 0), (0, 0)], None, [0, 1, 2, 0, 2, 3])
        self.mist, self.sky = quad(H.DOOR[0], H.DOOR[1]), scene.Mesh.sphere(60.0, 24, 12)
        yield 1.0

    # ------------------------------------------------------------------ the portals
    def signs(self, worlds):
        """What's behind the arches, in their order: Worlds."""
        self.worlds = list(worlds)
        for w in self.worlds:
            self.sign_for(w)

    def sign_for(self, w):
        """Its board, and its picture."""
        if w.title not in self.boards:
            self.boards[w.title] = scene.Texture(lettered(w.title, 672, 115), repeat=False)
        self.look_at(w)

    def look_at(self, w):
        """Its picture, as it is now."""
        pixels = getattr(w, "pixels", None)              # (a friend's: it's in no file)
        file = w.seen() if hasattr(w, "seen") else w.picture
        try:
            at = file, os.stat(file).st_mtime_ns
        except OSError:
            at = None if pixels is None else id(pixels)
        was = self.pictures.get(w.name)
        if was is not None and was[0] == at:
            return
        if was is not None and was[1] is not None:
            was[1].delete()
        tex = None
        if pixels is not None:
            tex = scene.Texture(np.ascontiguousarray(pixels), repeat=False)
        elif at is not None:
            try:
                a = pngio.read_png(file)
                a = a[::max(1, a.shape[1] // 640), ::max(1, a.shape[1] // 640)]
                tex = scene.Texture(np.ascontiguousarray(a), repeat=False)
            except (OSError, ValueError):
                pass
        self.pictures[w.name] = at, tex

    # ------------------------------------------------------------------ a frame
    def _lit(self, eye, middle, radius, turn=None):
        """The lamps that matter most to something there."""
        p, strong, reach = self._lamps
        d = np.maximum(0.0, np.sqrt(((p - middle)**2).sum(1)) - radius)
        much = strong * np.maximum(0.0, 1.0 - d / reach)
        near = [self.lamps[i] for i in np.argsort(-much, kind="stable")[:hifi_view.LAMPS] if much[i] > 0]
        if turn is not None:
            near = [(turn[:3, :3] @ p + turn[:3, 3], c, r) for p, c, r in near]
        return [(tuple(p - eye), tuple(c), r) for p, c, r in near]

    def solids(self, eye, rooms=None, turn=None, more=(), far=120.0):
        """The house's rooms (all, or those named), and more: [(Thing, matrix, ...)]. turn: a matrix it all goes
        through: the mirror's."""
        v, M = self.view, place(-np.asarray(eye, float))
        at, colour, reach = (np.array(q, float) for q in zip(*self.lamps))
        self._lamps = at, colour.max(1) * reach, reach
        if turn is not None:
            M = M @ turn
        if turn is not None:
            g.glFrontFace(g.GL_CW)                       # (inside out, as mirrors are)
        some = []
        for t, room in self.rooms:
            if (rooms is None or room in rooms) and v.sees(t, M, 0.05, far):
                some.append((t, M, {"lights": self._lit(eye, t.middle, t.radius, turn)}))
        for t in more:
            m = np.asarray(t[1], float)
            if v.sees(t[0], M @ m, 0.05, far):
                own = t[-1] if isinstance(t[-1], dict) else {}
                rest = t[2:-1] if own else t[2:]
                some.append((t[0], M @ m, *rest, {
                    **own, "lights": self._lit(eye, m[:3, :3] @ t[0].middle + m[:3, 3], t[0].radius, turn)}))
        v.draw(some, 0.05, far)
        g.glFrontFace(g.GL_CCW)

    def draw(self, camera, frame, eye, time, more=(), glows=None, near=None, mirror=None, beat=1.0,
             rooms=None):
        """near: {arch number: 0 to 1}, how near somebody is; mirror: things only seen in it, if it's to be drawn;
        glows(glow, back): draws more that shines, back being the matrix from the house's axes to the picture's;
        rooms: only these (all there are, or with no "hall" among them nothing of the rest)."""
        eye = np.asarray(eye, float)
        look = planet_view.Look(camera, frame, tuple(eye), sun=MOON, colour=(0.35, 0.42, 0.6))
        v, back = self.view, place(-eye)
        g.glClearColor(0.02, 0.02, 0.03, 1.0)
        g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
        self.glow.begin(look)
        g.glDepthMask(False)
        self.glow.draw("sky", self.sky, np.eye(4))
        g.glDepthMask(True)
        v.begin(look, sky=np.array(SKY) * beat, ground=np.array(GROUND) * beat, outside=0.0)
        self.solids(eye, rooms, more=more)
        if mirror is not None:
            self.solids(eye, ("dressing", "hall"), self.reflection(), (*mirror, *more), 40.0)
        if rooms is not None and "hall" not in rooms:
            if glows is not None:
                glows(self.glow, back)
            g.glBindTexture(g.GL_TEXTURE_2D, 0)
            return
        v.lights = []
        v.draw([(self.dome, back)], 0.05, 200.0)
        for arch in (*self.house.arches, self.house.here, self.house.new):
            self._portal(arch, back, time, (near or {}).get(arch.n, 0.0))
        for arch, colour in ((self.house.mist, (0.62, 0.72, 0.92)), (self.house.shop, (1.0, 0.74, 0.50))):
            self.glow.draw("mist", self.mist, back @ arch.matrix, clear=True, time=time, colour=colour,
                           near=(near or {}).get(arch.n, 0.0))
        fire = place(self.house.fire, self.house.fire_turn)
        self.glow.draw("fire", self.flame, back @ fire @ place((0, -0.22, 0.02)), clear=True, time=time)
        if glows is not None:
            glows(self.glow, back)
        g.glBindTexture(g.GL_TEXTURE_2D, 0)

    def between(self, camera, frame, world, time, yaw=0.0, far=3.0, open_=0.5):
        """On the way to a world: nothing but the stars, and its portal, that faces you, so far off."""
        look = planet_view.Look(camera, frame, (0.0, 0.0, 0.0), sun=MOON, colour=(0.35, 0.42, 0.6))
        g.glClearColor(0.0, 0.0, 0.0, 1.0)
        g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
        self.glow.begin(look)
        g.glDepthMask(False)
        self.glow.draw("sky", self.sky, np.eye(4))
        g.glDepthMask(True)
        way = np.array((math.sin(math.radians(yaw)), 0.0, math.cos(math.radians(yaw))))
        arch = H.Arch(tuple(way * far - (0, 1.65, 0)), yaw + 180.0, 0)
        lamp = way * (far - 1.2) + (0, 0.75, 0)
        self.view.begin(look, sky=np.array(SKY), ground=np.array(GROUND), outside=0.0)
        self.view.lights = [(tuple(lamp), (4.5, 3.6, 2.4), 6.0)]
        self.view.draw([(self.frame, arch.matrix)], 0.05, 60.0)
        self.view.lights = []
        self._portal(arch, np.eye(4), time, open_, world)
        g.glBindTexture(g.GL_TEXTURE_2D, 0)

    def _portal(self, arch, back, time, near, world=None):
        w = world or self.here if arch.n == -2 or world else \
            self.worlds[arch.n] if 0 <= arch.n < len(self.worlds) else None
        m = back @ arch.matrix
        d = m[:3, 3]
        ahead = -self.glow.view[2, :3]
        if float(ahead @ d) < -2.0 or arch.n >= 0 and float(d @ m[:3, 2]) > 0.5:   # (behind us, or seen from behind)
            return
        a, b = colours(w.name) if w is not None else ((0.55, 0.60, 0.70), (0.10, 0.12, 0.17))
        tex = self.pictures.get(w.name, (None, None))[1] if w is not None else None
        how = dict(time=time + arch.n * 3.7, seed=float(arch.n % 17), near=near, colour=a, tint=b,
                   shade=1.0 if w is not None else 0.35)
        self.glow.draw("world", self.bow, m, tex, **how)
        self.glow.draw("floor", self.sill, m @ place((0, 0.012, 0)), tex, **how)
        self.glow.draw("veil", self.veil, m, clear=True, **how)
        if w is not None:
            at = (0, H.HUNG[0] - H.SIGN[2], H.HUNG[1]) if arch.n == -2 else (0, 0, 0.047)
            self.glow.draw("sign", self.sign, m @ place(at), self.boards[w.title], clear=True)

    @staticmethod
    def reflection():
        """The matrix that turns the dressing room round behind its mirror."""
        m = np.diag([-1.0, 1.0, 1.0, 1.0])
        m[0, 3] = 2 * H.GLASS
        return m
