"""The ground of a 2D strategy battle (procibattle.warfield's Fields): cliffs, ramps, pools, the mat and the fog,
drawn as one flat picture seen from the south, the way war_art's sprites are.

    ground = war_ground.Ground(field)
    ground.look(seen, known, mat)           # rows of bits, as warfront.World keeps them
    ground.step(dt)                         # the fog clears and settles bit by bit
    ground.draw(view, time)                 # view: as war_art.Batch.draw has it
    ground.height(x, y)                     # how high a place is, in cells
    ground.flat(x, y, up=0.0), ground.under(fx, fy)     # a place on the picture, and the place that's there
"""
import math

import numpy as np

from andopy_gui import scene
from andopy_gui.gl import gles as g
from andopy_gui.maker.war_art import COS, LEVEL, SIN
from procibattle import warart
from procibattle.noise import fbm

_VS = """#version 300 es
layout(location = 0) in vec3 position;      // x, y (down the map), and how high
layout(location = 1) in vec3 normal;
layout(location = 3) in vec4 color;         // pool, shade, steep, how high in levels
uniform vec4 view;
uniform vec2 slant;                         // its sine and cosine
uniform float size;
out vec3 v_at;
out vec3 v_normal;
out vec4 v_what;
void main() {
    v_at = position;
    v_normal = normal;
    v_what = color;
    float down = position.y * slant.x - position.z * slant.y;
    float near = position.y * slant.y + position.z * slant.x;
    gl_Position = vec4((position.x - view.x) * view.z, (view.y - down) * view.w, 0.9 - 1.6 * near / size, 1.0);
}
"""
_FS = """#version 300 es
precision highp float;
precision mediump sampler2DArray;
in vec3 v_at;
in vec3 v_normal;
in vec4 v_what;
uniform sampler2DArray pages;               // low, mid, high, cliff, pool, mat
uniform sampler2D state;                    // how much can be seen, and the mat
uniform float size;
uniform float time;
uniform float glows;                        // pools that need no light
uniform float still;                        // pools that don't move
uniform vec3 shore;
out vec4 frag;
void main() {
    vec2 uv = v_at.xy / 8.0;
    vec3 n = normalize(v_normal);
    vec4 st = texture(state, v_at.xy / size);
    vec3 low = texture(pages, vec3(uv, 0.0)).rgb, mid = texture(pages, vec3(uv, 1.0)).rgb;
    vec3 high = texture(pages, vec3(uv, 2.0)).rgb;
    vec3 c = mix(mix(low, mid, smoothstep(0.3, 0.7, v_what.a)), high, smoothstep(1.3, 1.7, v_what.a));
    vec4 grown = texture(pages, vec3(uv, 5.0));
    float mat = smoothstep(0.35, 0.6, st.g + (grown.g - 0.3) * 0.5);
    c = mix(c, grown.rgb, mat * 0.92);
    float k = v_at.z * 0.55;
    vec3 face = mix(texture(pages, vec3(v_at.x * 0.3, k, 3.0)).rgb, texture(pages, vec3(v_at.y * 0.3, k, 3.0)).rgb,
                    smoothstep(0.35, 0.65, abs(n.x) / (abs(n.x) + abs(n.y) + 0.001)));
    float steep = smoothstep(0.84, 0.6, n.z);
    c = mix(c, face, steep);
    float sun = max(dot(n, normalize(vec3(-0.62, 0.2, 1.0))), 0.0);
    float light = (0.42 + 0.62 * sun + 0.22 * max(n.y, 0.0)) * mix(v_what.g, 1.0, steep * 0.6) + steep * 0.28;
    c *= light;
    float wet = smoothstep(0.47, 0.53, v_what.r);
    if (wet > 0.0) {
        float t = time * (1.0 - still);
        vec2 sway = vec2(sin(t * 0.5 + v_at.y * 1.3), cos(t * 0.4 + v_at.x * 1.1)) * 0.012 * (1.0 - still);
        vec3 pool = texture(pages, vec3(uv + sway + vec2(t * 0.004, t * 0.002), 4.0)).rgb;
        pool *= mix(0.75 + 0.25 * v_what.g, 1.0 + 0.12 * sin(t * 1.3 + v_at.x), glows);
        float bank = 1.0 - smoothstep(0.53, 0.72, v_what.r);
        c = mix(c, mix(pool, shore, bank * 0.55), wet);
    }
    float seen = st.r;
    float grey = dot(c, vec3(0.3, 0.55, 0.15));
    c = mix(vec3(grey) * vec3(0.8, 0.88, 1.05), c, smoothstep(0.3, 0.9, seen)) * smoothstep(0.02, 1.0, seen);
    frag = vec4(c, 1.0);
}
"""
SHORES = {
    "rust": (0.62, 0.34, 0.16), "glacier": (0.85, 0.93, 1.0), "verdant": (0.55, 0.72, 0.6), "ash": (1.0, 0.72, 0.25),
    "deck": (0.62, 0.66, 0.7)
}
KNOWN = 0.42  # how bright what was seen once is


def _up(a, sub):
    """A square of cells as a finer square of corners, straight lines between the cells' middles."""
    n = a.shape[0]
    t = np.arange(n * sub + 1) / sub - 0.5
    i = np.clip(np.floor(t).astype(int), 0, n - 2)
    f = np.clip(t - i, 0.0, 1.0)
    rows = a[i] * (1 - f)[:, None] + a[i + 1] * f[:, None]
    return rows[:, i] * (1 - f) + rows[:, i + 1] * f


def heights(field, sub=4, seed=0):
    """(how high each corner is, in levels; how much of a pool each is in): (n * sub + 1) squared."""
    n = field.n
    h = np.array(field.h, np.float32)
    wall = np.array(field.wall)
    foot, pool = wall == "cliff", (wall == "pool").astype(np.float32)
    ramp = (h != np.floor(h)).astype(np.float32)
    near = np.pad(h, 1, mode="edge")
    around = np.max([near[1 + a:n + 1 + a, 1 + b:n + 1 + b] for a in (-1, 0, 1) for b in (-1, 0, 1)], 0)
    top = np.where(foot, np.ceil(around - 0.01), h)  # the high ground comes out over the foot of a cliff...
    size = n * sub + 1
    rng = np.random.default_rng([seed, n])
    m = 1 << int(math.ceil(math.log2(size)))
    rough = (fbm(m, rng, 24, 4)[:size, :size] - 0.5) * 0.5
    fine = (fbm(m, rng, 60, 3)[:size, :size] - 0.5) * 0.3
    cut = np.zeros((size, size), np.float32)
    for level in (1, 2):  # ...and drops, not quite in a line, before the open ground
        part = _up((top >= level - 0.01).astype(np.float32), sub)
        k = np.clip((part + rough + fine - 0.62) / 0.24, 0, 1)
        k = np.where(part >= 0.999, 1.0, np.where(part <= 0.5, 0.0, k))
        cut += k * k * (3 - 2 * k)
    easy = np.clip(_up(np.maximum(ramp, 0), sub) * 1.6, 0, 1)
    spread = np.pad(ramp, 1)
    by = np.max([spread[1 + a:n + 1 + a, 1 + b:n + 1 + b] for a in (-1, 0, 1) for b in (-1, 0, 1)], 0)
    easy = np.maximum(easy, np.clip(_up(((by > 0) & ~foot).astype(np.float32), sub) * 2 - 1, 0, 1))
    out = cut * (1 - easy) + _up(np.where(foot, top, h), sub) * easy
    wet = _up(pool, sub)
    wet = np.where((wet > 0.02) & (wet < 0.98), np.clip(wet + (rough + fine) * 0.55, 0, 1), wet)
    return out.astype(np.float32), wet.astype(np.float32)


def _soft(a):
    """Rounds the corners off a square of cells."""
    for _ in range(2):
        p = np.pad(a, 1, mode="edge")
        p = p[:-2] + 2 * p[1:-1] + p[2:]
        a = (p[:, :-2] + 2 * p[:, 1:-1] + p[:, 2:]) / 16
    return a


class Ground:

    def __init__(self, field, sub=None):
        self.field, self.n = field, field.n
        self.sub = sub or (4 if field.n <= 80 else 3)
        n, sub = self.n, self.sub
        self.levels, wet = heights(field, sub, field.seed)
        size = n * sub + 1
        up = self.levels * LEVEL - np.clip(wet * 2 - 0.4, 0, 1) * 0.22
        self.up = up
        y, x = np.mgrid[0:size, 0:size].astype(np.float32) / sub
        gy, gx = np.gradient(up, 1.0 / sub)
        normal = np.stack([-gx, -gy, np.ones_like(up)], -1)
        normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
        shade = np.ones_like(up)  # what's to the left of it, and higher, keeps the sun off
        for k in range(1, int(1.3 * sub) + 1):
            left = np.empty_like(up)
            left[:, k:], left[:, :k] = up[:, :-k], up[:, :1]
            shade = np.minimum(shade, 1 - 0.38 * np.clip((left - up - k / sub / 0.62) * 5, 0, 1))
        soft = np.pad(shade, 1, mode="edge")
        shade = (soft[:-2, 1:-1] + soft[2:, 1:-1] + soft[1:-1, :-2] + soft[1:-1, 2:] + 2 * soft[1:-1, 1:-1]) / 6
        what = np.stack([wet, shade, np.zeros_like(up), self.levels], -1)
        i = np.arange(size - 1)
        a = (i[:, None] * size + i[None]).ravel()  # row by row, so that some rows can be drawn alone
        quads = np.stack([a, a + size, a + 1, a + 1, a + size, a + size + 1], 1).astype(np.uint32)
        self.mesh = scene.Mesh(
            np.stack([x, y, up], -1).reshape(-1, 3), normal.reshape(-1, 3), None, what.reshape(-1, 4), quads.ravel())
        self.shader = scene.Shader(_VS, _FS)
        look = warart.ground(field.theme, 256)
        pages = [
            np.concatenate([look[k], np.full((256, 256, 1), 255, np.uint8)], 2)
            for k in ("low", "mid", "high", "cliff", "pool")
        ] + [warart.mat(256)]
        self.pages = g.glGenTextures(1)
        g.glPixelStorei(g.GL_UNPACK_ALIGNMENT, 1)
        g.glBindTexture(g.GL_TEXTURE_2D_ARRAY, self.pages)
        g.glTexImage3D(g.GL_TEXTURE_2D_ARRAY, 0, g.GL_RGBA8, 256, 256, len(pages), 0, g.GL_RGBA, g.GL_UNSIGNED_BYTE,
                       np.ascontiguousarray(np.stack(pages)))
        g.glGenerateMipmap(g.GL_TEXTURE_2D_ARRAY)
        g.glTexParameteri(g.GL_TEXTURE_2D_ARRAY, g.GL_TEXTURE_MIN_FILTER, g.GL_LINEAR_MIPMAP_LINEAR)
        g.glTexParameteri(g.GL_TEXTURE_2D_ARRAY, g.GL_TEXTURE_MAG_FILTER, g.GL_LINEAR)
        g.glBindTexture(g.GL_TEXTURE_2D_ARRAY, 0)
        self.state = g.glGenTextures(1)
        self.fog = np.zeros((n, n), np.float32)  # how much of each cell can be seen, and where it's going
        self.want = np.zeros((n, n), np.float32)
        self.mat, self.wants_mat = np.zeros((n, n), np.float32), np.zeros((n, n), np.float32)
        edge = np.array(field.wall) == "edge"
        self.inside = (~edge).astype(np.float32)
        self.stale = True

    def _bits(self, rows):
        raw = b"".join((r & ((1 << self.n) - 1)).to_bytes((self.n + 7) // 8, "little") for r in rows)
        return np.unpackbits(np.frombuffer(raw, np.uint8).reshape(self.n, -1), axis=1, bitorder="little")[:, :self.n]

    def look(self, seen=None, known=None, mat=None, now=False):
        """What can be seen, and has been (None: all of it), and where the mat lies. now: with no settling."""
        if seen is None:
            self.want = self.inside.copy()
        else:
            self.want = np.maximum(self._bits(seen), self._bits(known) * KNOWN) * self.inside
        if mat is not None:
            m = self._bits(mat).astype(np.float32)
            self.wants_mat = np.where(self.want > 0.9, m, self.wants_mat) if seen is not None else m
        if now:
            self.fog, self.mat, self.stale = self.want.copy(), self.wants_mat.copy(), True

    def step(self, dt):
        for name, to, pace in (("fog", self.want, 5.0), ("mat", self.wants_mat, 1.2)):
            a = getattr(self, name)
            d = to - a
            if np.abs(d).max() > 0.004:
                a += d * min(1.0, pace * dt)
                self.stale = True

    def _send(self):
        a = np.zeros((self.n, self.n, 4), np.uint8)
        a[..., 0], a[..., 1], a[..., 3] = _soft(self.fog) * 255, _soft(self.mat) * 255, 255
        g.glBindTexture(g.GL_TEXTURE_2D, self.state)
        g.glPixelStorei(g.GL_UNPACK_ALIGNMENT, 1)
        g.glTexImage2D(g.GL_TEXTURE_2D, 0, g.GL_RGBA, self.n, self.n, 0, g.GL_RGBA, g.GL_UNSIGNED_BYTE, a)
        for k, v in ((g.GL_TEXTURE_MIN_FILTER, g.GL_LINEAR), (g.GL_TEXTURE_MAG_FILTER, g.GL_LINEAR),
                     (g.GL_TEXTURE_WRAP_S, g.GL_CLAMP_TO_EDGE), (g.GL_TEXTURE_WRAP_T, g.GL_CLAMP_TO_EDGE)):
            g.glTexParameteri(g.GL_TEXTURE_2D, k, v)
        self.stale = False

    def draw(self, view, time=0.0):
        if self.stale:
            self._send()
        s = self.shader.use()
        s.set("view", tuple(float(v) for v in view))
        s.set("slant", (SIN, COS))
        s.set("size", float(self.n))
        s.set("time", time % 1000.0)
        theme = self.field.theme
        s.set("glows", 1.0 if theme == "ash" else 0.0)
        s.set("still", 1.0 if theme in ("deck", "glacier", "rust") else 0.0)
        s.set("shore", SHORES.get(theme, (0.6, 0.6, 0.6)))
        s.set("pages", 0)
        s.set("state", 1)
        g.glActiveTexture(g.GL_TEXTURE0 + 1)
        g.glBindTexture(g.GL_TEXTURE_2D, self.state)
        g.glActiveTexture(g.GL_TEXTURE0)
        g.glBindTexture(g.GL_TEXTURE_2D_ARRAY, self.pages)
        g.glEnable(g.GL_DEPTH_TEST)
        g.glDepthMask(True)
        g.glDisable(g.GL_CULL_FACE)
        g.glDisable(g.GL_BLEND)
        rows = self.n * self.sub  # only those on the screen
        top, bottom = view[1] - 1 / view[3], view[1] + 1 / view[3]
        a = min(rows, max(0, int(top / SIN * self.sub) - 1))
        b = min(rows, max(a, int((bottom + 2 * LEVEL * COS) / SIN * self.sub) + 2))
        if b > a:
            g.glBindVertexArray(self.mesh.vao)
            wide = 4 if self.mesh.index_type == g.GL_UNSIGNED_INT else 2
            g.glDrawElements(g.GL_TRIANGLES, (b - a) * rows * 6, self.mesh.index_type, a * rows * 6 * wide)
            g.glBindVertexArray(0)
        g.glDisable(g.GL_DEPTH_TEST)
        g.glBindTexture(g.GL_TEXTURE_2D_ARRAY, 0)

    # -- places

    def height(self, x, y):
        t = self.sub
        i = min(max(int(x * t), 0), self.n * t - 1)
        j = min(max(int(y * t), 0), self.n * t - 1)
        a, b = min(max(x * t - i, 0.0), 1.0), min(max(y * t - j, 0.0), 1.0)
        u = self.up
        return float((u[j, i] * (1 - a) + u[j, i + 1] * a) * (1 - b) + (u[j + 1, i] *
                                                                        (1 - a) + u[j + 1, i + 1] * a) * b)

    def flat(self, x, y, up=0.0):
        """Where on the picture a place on the ground is, or one that's up above it, in cells across."""
        return x, y * SIN - (self.height(x, y) + up) * COS

    def under(self, fx, fy):
        """The place that's seen at a point of the picture."""
        best = None
        for up in (2 * LEVEL, LEVEL, 0.0):  # (from the top: what's higher is in front)
            y = (fy + up * COS) / SIN
            for _ in range(6):
                y += (fy - self.flat(fx, y)[1]) / SIN * 0.7
            off = abs(self.flat(fx, y)[1] - fy)
            if best is None or off < best[0] - 0.02:
                best = off, y
        return fx, best[1]

    def seen(self, x, y):
        """How bright it is there: 0 where nobody has been, 1 where somebody's looking."""
        i, j = int(x), int(y)
        return float(self.fog[j, i]) if 0 <= i < self.n and 0 <= j < self.n else 0.0

    def delete(self):
        self.mesh.delete()
        self.shader.delete()
        g.glDeleteTextures([self.pages, self.state])
