"""The models of a space game, made as they're wanted: procibattle.hifi's take from a tenth of a second to ten each, so
a thread makes them while the game goes on (roughly at first, then in full), and what's been made is kept on disk.

    store = cosmos_art.Store()
    m = store.ship("corvette", "league", 3, 0.4)     # 0.4: how much of the screen it fills. A Model, or None as yet
    m.made                                           # the hulls.Ship itself (engines, turrets, holds(...) and so on)
    m.things["body"]                                 # hifi_view.Things on the GPU
    store.step()                                     # each frame: a little of what's been made goes to the GPU
    store.need([("station", "port", "league", 2, 1.0)])      # for a loading screen: how much of it is there, 0 to 1

    glow = cosmos_art.Glow()                         # light that adds up: shots, flames, blasts, dust
    glow.dot(p, r, colour); glow.streak(a, b, r, colour)
    glow.draw(look, near, far)

matrix(q, at, size) and turn_y(yaw, at) make the 4x4 matrices everything's drawn with.
"""
import math
import heapq
import itertools
import os
import threading
import time

import numpy as np

from andopy_gui import scene
from andopy_gui.gl import gles as g
from andopy_gui.maker import cosmos_make, hifi_view, planet_view
from andopy_gui.maker.cosmos_make import Packed

KEPT = 700 * 2**20  # bytes of models kept on disk
DETAILS = (1.0, 0.5, 0.2)


def matrix(q, at=(0.0, 0.0, 0.0), size=1.0):
    """From a quaternion (w, x, y, z)."""
    w, x, y, z = q
    m = np.eye(4)
    m[:3, :3] = ((1 - 2 * (y * y + z * z), 2 * (x * y - w * z),
                  2 * (x * z + w * y)), (2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)),
                 (2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)))
    if size != 1.0:
        m[:3, :3] *= size
    m[:3, 3] = at
    return m


def turn_y(yaw, at=(0.0, 0.0, 0.0), size=1.0):
    """Turned about Y by radians: 0 looks along +Z, a quarter turn along +X."""
    s, c = np.sin(yaw), np.cos(yaw)
    m = np.eye(4)
    m[0, 0], m[0, 2], m[2, 0], m[2, 2] = c, s, -s, c
    if size != 1.0:
        m[:3, :3] *= size
    m[:3, 3] = at
    return m


def frame(x, y, z, at=(0.0, 0.0, 0.0)):
    """From three axes."""
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, y, z, at
    return m


class Model:
    """Something made, and on the GPU."""

    def __init__(self, key, made):
        self.key, self.made, self.used = key, made, 0.0
        self.todo, self.things = {}, {}
        self.interior, self.weight = None, 0
        if key[0] in ("ball", "sky"):
            return
        rooms = key[0] in ("aboard", "arc deck", "cabin", "city rooms", "anchor deck")
        interior = made if rooms else getattr(made, "_inside", None)
        if not rooms:
            a = made.a if isinstance(made, Packed) else getattr(made, "arrays", None)
            if isinstance(made, Packed):
                self.todo["body"] = made
            elif isinstance(a, dict):
                self.todo["body"] = a
                if isinstance(getattr(made, "tub", None), Packed):  # (what a mech's driver has round them)
                    self.todo["tub"] = made.tub
            else:
                self.todo["body"] = made.body
                self.todo.update({k: v for k, v in made.parts.items() if isinstance(v, Packed)})
                glass = getattr(made, "glass", None)
                if isinstance(glass, Packed):
                    self.todo["glass"] = glass
        if interior is not None:
            self.todo["inside"] = interior.solid
        self.interior = interior

    def upload(self):
        """One part of it. Gives whether that's all."""
        if self.todo:
            k = next(iter(self.todo))
            v = self.todo.pop(k)
            a = v if isinstance(v, dict) else v.arrays()
            if len(a["idx"]):
                self.things[k] = hifi_view.Thing(a)
                self.things[k].of = v
                self.weight += len(a["pos"]) * 56 + len(a["idx"]) * 12
        return not self.todo

    def delete(self):
        for t in self.things.values():
            t.delete()
        self.things = {}


class Store:
    """See the module doc. detail: 1 (a PC's) or less: what's drawn close to."""

    MOST = 900 * 2**20  # bytes on the GPU

    def __init__(self, detail=1.0, disk=True, threads=None):
        self.detail, self.models, self.failed = detail, {}, {}
        self.queue, self.asked, self.want = [], {}, threading.Condition()
        self.count, self.made, self.stopped, self.now = itertools.count(), [], False, 0.0
        self.folder = os.path.join(cosmos_make.top(), cosmos_make.stamp()) if disk else None
        # on a PC other processes do the making; a phone has only this one
        self.helped = planet_view.helped()
        for _ in range(threads or (max(1, min(3, (os.cpu_count() or 2) - 1)) if self.helped else 1)):
            threading.Thread(target=self._work, daemon=True).start()

    # ------------------------------------------------------------------ making
    def _work(self):
        helper = None
        while True:
            with self.want:
                while not self.queue and not self.stopped:
                    self.want.wait()
                if self.stopped:
                    if helper is not None:
                        helper.close()
                    return
                _, _, key = heapq.heappop(self.queue)
                if self.asked.get(key) == "making" or key in self.models:
                    continue
                self.asked[key] = "making"
            try:
                if self.helped and helper is None:
                    helper = cosmos_make.Helper(self.folder)
                got = helper.fetch(key) if helper is not None else None
                if got is None:
                    got = cosmos_make.fetch(key, self.folder)
            except Exception as e:  # noqa: BLE001  (one model that can't be made mustn't stop the rest)
                self.failed[key] = e
                got = None
            with self.want:
                self.made.append((key, got))
            time.sleep(0.002)

    def close(self):
        """Nothing more's to be made."""
        with self.want:
            self.stopped = True
            self.want.notify_all()

    def tidy(self):
        """Old models go from the disk, once it's holding more than it should."""
        top, files = cosmos_make.top(), []
        for here, _, names in os.walk(top):
            for n in names:
                p = os.path.join(here, n)
                try:
                    st = os.stat(p)
                    files.append((os.path.basename(here) == os.path.basename(self.folder or
                                                                             ""), st.st_mtime, st.st_size, p))
                except OSError:
                    pass
        size = sum(f[2] for f in files)
        for ours, _, n, p in sorted(files):
            if size <= KEPT and ours:
                break
            if size <= KEPT / 2:
                break
            try:
                os.remove(p)
                size -= n
            except OSError:
                pass

    def ask(self, key, order=5.0):
        """Have something made, the lowest order first."""
        with self.want:
            old = self.asked.get(key)
            if key in self.models or old == "making" or key in self.failed or old is not None and old <= order:
                return
            self.asked[key] = order
            heapq.heappush(self.queue, (order, next(self.count), key))
            self.want.notify()

    def step(self, seconds=0.004):
        """What's been made goes to the GPU, for so long at the most."""
        self.now = t0 = time.monotonic()
        while self.made:
            key, got = self.made[0]
            m = self.models.get(key)
            if m is None:
                if got is None:
                    self.made.pop(0)
                    self.asked.pop(key, None)
                    continue
                m = Model(key, got)
                m.used = t0
            while not m.upload():
                pass
            self.models[key] = m
            self.asked.pop(key, None)
            self.made.pop(0)
            if time.monotonic() - t0 > seconds:
                break
        if sum(m.weight for m in self.models.values()) > self.MOST:
            for k in sorted(self.models, key=lambda k: self.models[k].used)[:12]:
                if t0 - self.models[k].used > 20.0:
                    self.models.pop(k).delete()

    def get(self, key, order=5.0):
        """A Model, or None: it's asked for then."""
        m = self.models.get(key)
        if m is None:
            self.ask(key, order)
            return None
        m.used = self.now
        return m

    def need(self, keys):
        """How much of these is there, 0 to 1; what isn't is asked for first."""
        for i, k in enumerate(keys):
            self.ask(k, i * 0.001)
        self.step(0.02)
        return sum(k in self.models or k in self.failed for k in keys) / max(1, len(keys))

    # ------------------------------------------------------------------ in as much detail as shows
    def best(self, key, much, order=5.0):
        """The best there is of a key without its detail, for something that fills so much of the screen."""
        want = 0 if much > 0.30 else 1 if much > 0.09 else 2
        if self.detail < 0.9:
            want = min(2, want + 1)
        for i in [want] + [i for i in (0, 1, 2) if i != want]:
            m = self.models.get(key + (DETAILS[i], ))
            if m is not None:
                break
        if m is None:
            self.ask(key + (0.2, ), order - 3.0)
        if want < 2 and (m is None or m.key[-1] != DETAILS[want]):
            self.ask(key + (DETAILS[want], ), order + 1.0 - min(1.0, much))
        if m is not None:
            m.used = self.now
        return m

    def ship(self, kind, style, seed, much=0.5):
        return self.best(("ship", kind, style, seed % 4), much)

    def station(self, kind, style, seed, much=0.5):
        if 0.09 < much <= 0.30:  # (the middle detail costs as much as the whole)
            much = 0.05
        return self.best(("station", kind, style, seed % 3), much, 4.0)

    def person(self, people, role, seed, much=0.5):
        return self.best(("person", people, role, seed % 9), much, 4.5)

    def beast(self, sp, size, much=0.5):
        return self.best(("beast", sp.seed, sp.climate, sp.plan, round(size, 2)), much, 4.5)

    def house(self, kind, style, seed, much=1.0):
        return self.get(("house", kind, style, seed, 1.0), 4.0)

    def afield(self, kind, style="league", seed=0):
        return self.get(("afield", kind, style, seed), 4.2)


# --------------------------------------------------------------------------- what keeps a dock's air in
_VEIL_VS = """#version 300 es
precision highp float;
layout(location = 0) in vec2 corner;
uniform mat4 view, projection, model;
uniform vec2 half_size;
out vec2 v_at;
out vec3 v_eye;
void main() {
    v_at = corner * half_size;
    vec4 p = view * model * vec4(v_at, 0.0, 1.0);
    v_eye = p.xyz;
    gl_Position = projection * p;
}
"""
_VEIL_FS = """#version 300 es
precision highp float;
in vec2 v_at;
in vec3 v_eye;
uniform vec2 half_size;
uniform vec3 colour, way, by;                            // way: its face, as the eye has it; by: what goes through, and
uniform float time, strong;                              // how near it is
uniform vec4 rings[4], more[4];                          // where ships' shields go through: an ellipse (its middle's in
uniform int n_rings;                                     // more) where the form's 1; more: how strong, how open
out vec4 frag;
float rnd(vec2 p) { p = fract(p * vec2(0.1031, 0.1030)); p += dot(p, p.yx + 33.33); return fract((p.x + p.y) * p.x); }
float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(rnd(i), rnd(i + vec2(1, 0)), f.x), mix(rnd(i + vec2(0, 1)), rnd(i + vec2(1, 1)), f.x), f.y);
}
// little squares that come and go, each in its own time; what's too small to be seen is even
float bits(vec2 p, float cell, float rate) {
    vec2 q = p / cell, w = fwidth(q), c = floor(q);
    float seen = 1.0 - smoothstep(0.25, 0.8, max(w.x, w.y));
    float r = rnd(c), t = time * rate + r * 17.0, on = mix(rnd(c + floor(t)), rnd(c + floor(t) + 1.0), fract(t));
    vec2 e = abs(fract(q) - 0.5);
    float square = 1.0 - smoothstep(0.34, 0.44, max(e.x, e.y));
    return mix(0.16, square * smoothstep(0.62, 1.0, on), seen);
}
void main() {
    float cell = clamp(half_size.y / 40.0, 0.06, 0.6);
    vec2 edge = half_size - abs(v_at);
    float rim = exp(-min(edge.x, edge.y) / (cell * 5.0));
    vec2 drift = vec2(time * 0.11, -time * 0.23) * 0.5;
    float haze = noise(v_at / (cell * 14.0) + drift) * 0.6 + noise(v_at / (cell * 5.0) - drift * 1.7) * 0.4;
    float line = v_at.y / (cell * 1.5) - time * 1.3, thin = 1.0 - smoothstep(0.3, 0.9, fwidth(line));
    float rows = mix(0.5, 0.5 + 0.5 * sin(line * 6.2832), thin);
    float sweep = pow(0.5 + 0.5 * sin(v_at.y / half_size.y * 2.2 - time * 0.8), 14.0);
    float some = bits(v_at, cell, 1.1) * 0.9 + bits(v_at + 31.0, cell * 4.0, 0.5) * 0.35;
    float off = length(v_at - by.xy), wake = by.z * (exp(-off * off / 500.0) +
        0.6 * exp(-abs(off - fract(time * 0.7) * 40.0) * 0.35));
    float flat_on = abs(dot(normalize(v_eye), way));     // (seen along its face there's more of it in the way)
    float much = 0.05 + 0.13 * haze + 0.05 * rows + 0.22 * some * (0.35 + haze) + 0.10 * sweep + 0.55 * rim;
    much = (much + wake * (0.25 + 0.7 * some)) * (1.0 + 0.9 * pow(1.0 - flat_on, 3.0));
    float open = 1.0, white = 0.0;
    for (int i = 0; i < 4; i++) {
        if (i >= n_rings) break;
        vec2 p = v_at - more[i].xy;
        float f = sqrt(max(rings[i].x * p.x * p.x + 2.0 * rings[i].y * p.x * p.y + rings[i].z * p.y * p.y, 1e-6));
        float l = length(p), out_by = l - l / f, wide = rings[i].w;    // metres from the ring, and how big it is
        float line = exp(-out_by * out_by / (cell * cell * 2.0)) * more[i].w;
        float far_by = max(out_by, 0.0), run = far_by / (cell * 7.0) - time * 1.6;
        float waves = pow(0.5 + 0.5 * sin(run * 6.2832), 3.0) * exp(-far_by / wide) * more[i].z;
        much += waves * (0.16 + 1.1 * some) + line * 1.1;
        white = max(white, line);
        open *= mix(1.0, smoothstep(-cell * 0.5, 0.0, out_by), more[i].w);    // (nothing of it gets into the shield)
    }
    much *= open * strong;
    frag = vec4(mix(colour, vec3(0.55, 0.9, 1.0), white * 0.7) * much, 0.30 * clamp(much, 0.0, 1.0));
}
"""


class Veil:
    """Flat fields over the mouths of docks: a haze of small lights that come and go in squares, in rows that creep up.
    One isn't a ship's shield, and doesn't look it: nothing of it is round, or has six sides."""
    COLOUR = (0.16, 0.85, 0.62)

    def __init__(self):
        self.vao, self.some = None, []

    def add(self, matrix, wide, high, strong=1.0, by=None, rings=()):
        """matrix: its middle, in the picture, facing along z; by: a place in the picture that's going through. rings:
        what ships' shields cut out of it, [(where its form's 1: xx, xy, yy; its size), (its middle: x, y; how strongly
        it ripples; how open it is)]."""
        m, near = np.asarray(matrix, float), (0.0, 0.0, 0.0)
        if by is not None:
            p = np.linalg.solve(m, (*by, 1.0))
            near = float(p[0]), float(p[1]), math.exp(-abs(float(p[2])) / 14.0) * \
                (abs(p[0]) < wide * 0.6 and abs(p[1]) < high * 0.6)
        self.some.append((m, wide / 2, high / 2, strong, near, list(rings)))

    def draw(self, look, near, far, time):
        if not self.some:
            return
        if self.vao is None:
            self.shader = scene.Shader(_VEIL_VS, _VEIL_FS)
            self.vao, self.buffer = g.glGenVertexArrays(1), g.glGenBuffers(1)
            g.glBindVertexArray(self.vao)
            g.glBindBuffer(g.GL_ARRAY_BUFFER, self.buffer)
            g.glBufferData(g.GL_ARRAY_BUFFER, np.array((-1, -1, 1, -1, -1, 1, 1, 1), np.float32), g.GL_STATIC_DRAW)
            g.glEnableVertexAttribArray(0)
            g.glVertexAttribPointer(0, 2, g.GL_FLOAT, g.GL_FALSE, 8, 0)
        s, view = self.shader.use(), np.asarray(look.view, float)
        s.set("view", look.view)
        s.set("projection", look.projection(near, far))
        s.set("time", float(time % 1000.0))
        s.set("colour", self.COLOUR)
        g.glEnable(g.GL_DEPTH_TEST)
        g.glDepthMask(False)
        g.glDisable(g.GL_CULL_FACE)
        g.glEnable(g.GL_BLEND)
        g.glBlendFunc(g.GL_ONE, g.GL_ONE_MINUS_SRC_ALPHA)
        g.glBindVertexArray(self.vao)
        for m, x, y, strong, by, rings in self.some:
            s.set("n_rings", min(4, len(rings)))
            if rings:
                a = np.zeros((2, 4, 4), np.float32)
                a[:, :min(4, len(rings))] = np.asarray(rings[:4], np.float32).transpose(1, 0, 2)
                g.glUniform4fv(s.uniforms["rings"][0], 4, a[0].ravel())
                g.glUniform4fv(s.uniforms["more"][0], 4, a[1].ravel())
            s.set("model", m.astype(np.float32))
            s.set("half_size", (x, y))
            s.set("way", tuple(map(float, view[:3, :3] @ m[:3, 2])))
            s.set("by", by)
            s.set("strong", float(strong))
            g.glDrawArrays(g.GL_TRIANGLE_STRIP, 0, 4)
        g.glBindVertexArray(0)
        g.glDisable(g.GL_BLEND)
        g.glDepthMask(True)


_SKIN_VS = """#version 300 es
precision highp float;
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 3) in vec4 color;
uniform mat4 view, projection, model;
uniform mat3 turned;
out vec3 v_at, v_eye, v_way;
out vec2 v_cell;
void main() {
    vec4 w = model * vec4(position, 1.0), p = view * w;
    v_at = w.xyz;
    v_eye = p.xyz;
    v_way = mat3(view) * (turned * normal);
    v_cell = color.rg;
    gl_Position = projection * p;
}
"""
_SKIN_FS = """#version 300 es
precision highp float;
in vec3 v_at, v_eye, v_way;
in vec2 v_cell;
uniform vec4 plane;                                      // the field it's going through, and how far along it is
uniform vec3 colour;
uniform float time, wide, strong;                        // wide: how far from there it still shows
out vec4 frag;
void main() {
    float d = abs(dot(v_at, plane.xyz) - plane.w) / wide, line = smoothstep(0.78, 0.97, v_cell.x);
    float fres = pow(1.0 - abs(dot(normalize(v_way), normalize(v_eye))), 2.5);
    float fade = exp(-d * d * 1.6), touch = exp(-d * d * 160.0);
    float waves = pow(0.5 + 0.5 * sin(d * 11.0 - time * 9.0), 4.0) * exp(-d * 1.8);
    float some = 0.75 + 0.25 * sin(time * 7.0 + v_cell.y * 40.0);
    float a = fade * (0.07 + 0.34 * line * some + 0.35 * fres) + waves * (0.10 + 0.55 * line);
    a += touch * (0.5 + 0.5 * line);
    frag = vec4((colour * a + vec3(0.7, 0.85, 1.0) * touch * 0.45) * strong, 1.0);
}
"""


class Skins:
    """Ships' own shields, where they go through the field of a dock: bright along the line where the two meet, and
    fading away from it round the hull, as from a hit."""
    COLOUR = (0.30, 0.62, 1.0)

    def __init__(self):
        self.mesh, self.some = None, []

    def add(self, matrix, plane, wide, strong=1.0):
        """matrix: of a ball, to the picture; plane: (x, y, z, how far along), there; wide: how far it shows."""
        self.some.append((np.asarray(matrix, float), plane, wide, strong))

    def draw(self, look, near, far, time):
        if not self.some:
            return
        if self.mesh is None:
            from procibattle import shields
            h = shields.hex_sphere(3)
            self.mesh = scene.Mesh(h["positions"], h["normals"], h["uvs"], h["colors"], h["indices"])
            self.shader = scene.Shader(_SKIN_VS, _SKIN_FS)
        s = self.shader.use()
        s.set("view", look.view)
        s.set("projection", look.projection(near, far))
        s.set("time", float(time % 1000.0))
        s.set("colour", self.COLOUR)
        g.glEnable(g.GL_DEPTH_TEST)
        g.glDepthMask(False)
        g.glDisable(g.GL_CULL_FACE)
        g.glEnable(g.GL_BLEND)
        g.glBlendFunc(g.GL_ONE, g.GL_ONE)
        for m, plane, wide, strong in self.some:
            s.set("model", m.astype(np.float32))
            s.set("turned", np.linalg.inv(m[:3, :3]).T.astype(np.float32))
            s.set("plane", tuple(map(float, plane)))
            s.set("wide", float(wide))
            s.set("strong", float(strong))
            self.mesh.draw()
        g.glDisable(g.GL_BLEND)
        g.glDepthMask(True)


def crossing(field, ball):
    """Where a flat field (its matrix, facing along z) cuts a ball (its matrix, pulled out of shape as it may be): None,
    or ((xx, xy, yy), (x, y)) of the ellipse in the field's axes: it's where the form, round that middle, is 1."""
    m = np.linalg.inv(field) @ ball
    B = np.linalg.inv(m[:3, :3])
    c, B2 = B @ m[:3, 3], B[:, :2]
    P = B2.T @ B2
    mid = np.linalg.solve(P, B2.T @ c)
    k = 1.0 - float(np.sum((B2 @ mid - c)**2))
    return ((P[0, 0] / k, P[0, 1] / k, P[1, 1] / k), (float(mid[0]), float(mid[1]))) if k > 1e-4 else None


# --------------------------------------------------------------------------- light that adds up
_GLOW_VS = """#version 300 es
precision highp float;
layout(location = 0) in vec3 at;
layout(location = 1) in vec3 along;                      // half its length, to its far end (0: a round dot)
layout(location = 2) in vec4 colour;                     // with its radius
layout(location = 3) in vec2 corner;
uniform mat4 view, projection;
uniform float dot_size;                                  // the smallest it's drawn, as a share of its distance
out vec2 v_uv;
out vec3 v_colour;
void main() {
    vec3 p = (view * vec4(at, 1.0)).xyz, w = mat3(view) * along;
    float far = max(length(p), 0.01), r = max(colour.a, far * dot_size);
    vec3 side, up;
    float l = length(w);
    vec3 way = cross(w, p);
    if (l > 1e-5 && length(way) > 1e-6 * far) {
        side = w + w / l * r;
        up = normalize(way) * r;
    } else {
        side = vec3(r, 0.0, 0.0);
        up = vec3(0.0, r, 0.0);
    }
    v_uv = corner;
    float thin = colour.a / r;
    v_colour = colour.rgb * (l > 1e-5 ? thin : thin * thin);
    gl_Position = projection * vec4(p + side * corner.x + up * corner.y, 1.0);
}
"""
_GLOW_FS = """#version 300 es
precision mediump float;
in vec2 v_uv;
in vec3 v_colour;
out vec4 frag;
void main() {
    float d = clamp(1.0 - dot(v_uv, v_uv), 0.0, 1.0);
    vec3 c = v_colour * d * d;
    frag = vec4(c / (1.0 + 0.25 * c), 0.0);
}
"""


class Glow:
    """Dots and streaks of light, added to what's behind them. Places are from the eye."""

    MOST = 6000

    def __init__(self):
        self.vao, self.clear = None, True
        self.dots = []

    def dot(self, p, r, colour):
        self.dots.append((p[0], p[1], p[2], 0.0, 0.0, 0.0, colour[0], colour[1], colour[2], r))

    def streak(self, a, b, r, colour):
        self.dots.append(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2, (b[0] - a[0]) / 2, (b[1] - a[1]) / 2,
                          (b[2] - a[2]) / 2, colour[0], colour[1], colour[2], r))

    def many(self, rows):
        """(n, 10): the middle, half the length, the colour and the radius."""
        self.dots.extend(map(tuple, rows))

    def _make(self):
        s = self.shader = scene.Shader(_GLOW_VS, _GLOW_FS)
        s.use()
        self.vao = g.glGenVertexArrays(1)
        self.buffer = g.glGenBuffers(1)
        g.glBindVertexArray(self.vao)
        g.glBindBuffer(g.GL_ARRAY_BUFFER, self.buffer)
        for loc, n, at in ((0, 3, 0), (1, 3, 12), (2, 4, 24), (3, 2, 40)):
            g.glEnableVertexAttribArray(loc)
            g.glVertexAttribPointer(loc, n, g.GL_FLOAT, g.GL_FALSE, 48, at)
        g.glBindVertexArray(0)

    def draw(self, look, near, far, smallest=0.0008):
        if not self.dots:
            return
        if self.vao is None:
            self._make()
        a = np.array(self.dots[:self.MOST], np.float32)
        d = np.linalg.norm(a[:, :3], axis=1) - np.linalg.norm(a[:, 3:6], axis=1)
        a = a[(d < far) & (d + 2 * np.linalg.norm(a[:, 3:6], axis=1) > near)]
        if not len(a):
            return
        v = np.zeros((len(a), 6, 12), np.float32)
        v[:, :, :10] = a[:, None]
        v[:, :, 10:] = ((-1, -1), (1, -1), (1, 1), (-1, -1), (1, 1), (-1, 1))
        s = self.shader.use()
        s.set("view", look.view)
        s.set("projection", look.projection(near, far))
        s.set("dot_size", smallest)
        g.glEnable(g.GL_DEPTH_TEST)
        g.glDepthMask(False)
        g.glDisable(g.GL_CULL_FACE)
        g.glEnable(g.GL_BLEND)
        g.glBlendFunc(g.GL_ONE, g.GL_ONE)
        g.glBindVertexArray(self.vao)
        g.glBindBuffer(g.GL_ARRAY_BUFFER, self.buffer)
        g.glBufferData(g.GL_ARRAY_BUFFER, v, g.GL_DYNAMIC_DRAW)
        g.glDrawArrays(g.GL_TRIANGLES, 0, len(a) * 6)
        g.glBindVertexArray(0)
        g.glDisable(g.GL_BLEND)
        g.glDepthMask(True)
