"""The way back to the hub (andopy_gui.hub), for a world that's walked about in: a portal of stone, just behind where
you began, that's only there if the world was opened from the hub. Walk through it and you're in the gallery again.

    way = wayback.Way(view, save=game.save)       # save: called before you go, if there's anything to keep
    way.at(pos, ahead, floor)                     # you begin here, looking that way: at each level's start
    way.step(pos, ahead)                          # each frame: your feet, and the way you look (or walk)
    way.draw(cam, f, lights)                      # with the world, before whatever's in your hands

A game that walks with afoot.Feet has one already: feet.way, and all that's left to it is feet.way.draw(). floor(p): how
high the floor is at p, or None where there's none, or something in the way; the portal goes where there's room for it.
In a game whose props are something else than its floor, tell it: feet.way.at(pos, ahead, wayback.clear(push_out)).

Metres, +Y up. Without the hub it does nothing at all, so a game needn't ask; nor does one that's never been drawn.
"""
import contextlib
import json
import math
import os

import numpy as np

from andopy_gui import _platform, scene, vr

__all__ = ["Way", "amid", "clear", "from_hub", "land", "leave"]

HUB, PICTURE = "ANDOPY_HUB", "ANDOPY_HUB_PICTURE"        # set for its worlds: that it's there; and what it looks like
LAND = "ANDOPY_HUB_LAND"                                 # (and the file that says where in it one comes back)
TITLE = "The hub"
COLOUR, TINT = (1.0, 0.80, 0.52), (0.50, 0.24, 0.10)     # its veil's light, and its clouds'
FAR, NEAR = 60.0, 3.0                                    # how far off it's drawn, and how near it wakes up
FARTHER = (4.0, 5.0, 6.0)
TURNS = (180, 145, -145, 110, -110, 75, -75)             # where it's looked for: degrees from the way you look
OFF = (1.9, 1.5, 2.5, 3.2)                               # and how far off
ASIDE, ASIDE_OFF = (65, -65, 90, -90, 40, -40, 20, -20), (3.4, 2.8, 4.2, 5.2, 6.5, 8.0)     # with a camera behind you
# what must be free round its sill, beside it and before it: with room about it, or only just
_WIDE = ((0, 0), (-1.15, 0), (1.15, 0), (-0.6, 0), (0.6, 0), (0, 0.35), (-1.1, 0.35), (1.1, 0.35), (0, -0.6),
         (0, -1.1), (-1.0, -0.6), (1.0, -0.6), (-0.8, -1.2), (0.8, -1.2))
_TIGHT = (0, 0), (-0.55, 0), (0.55, 0), (0, 0.5), (0, -0.45)

_VS = """#version 300 es
precision highp float;
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec2 uv;
uniform mat4 view, projection, model;
out vec3 v_on, v_nor;
out vec2 v_uv;
void main() {
    v_on = position;
    v_nor = normal;
    v_uv = uv;
    gl_Position = projection * view * model * vec4(position, 1.0);
}
"""
_FS = """#version 300 es
precision highp float;
in vec3 v_on, v_nor;
in vec2 v_uv;
uniform sampler2D picture;
uniform float has, time, near, W, T;
uniform vec3 colour, tint, eye, sun, sky, sunlight;
uniform vec4 fog;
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
    # the arch: by the light there is, and by what comes out of it
    "stone": """
void main() {
    vec3 n = normalize(v_nor), a = abs(n);
    vec2 q = a.x > a.y && a.x > a.z ? v_on.zy : a.y > a.z ? v_on.xz : v_on.xy;
    float g = cloud(q * 9.0 + 3.0), h = noise(q * 70.0);
    vec3 c = vec3(0.50, 0.475, 0.45) * (0.62 + 0.55 * g + 0.12 * h);
    vec3 light = sky * (0.75 + 0.25 * n.y) + sunlight * max(0.0, dot(n, sun));
    vec3 to = vec3(clamp(v_on.x, -W * 0.3, W * 0.3), clamp(v_on.y, 0.5, T - 0.5), 0.0) - v_on;
    float d = length(to);
    light += colour * (0.30 + 0.25 * near) * max(0.0, 0.35 + dot(n, to / d)) / (0.3 + d * d);
    frag = vec4(mix(c * light, fog.rgb, fog.a), 1.0);
}
""",
    # what's beyond: a picture of it some way back, seen through the opening from whichever side
    "beyond": """
void main() {
    float r = W * 0.5, top = T - r, e = v_on.y > top ? r - length(v_on.xy - vec2(0.0, top)) : r - abs(v_on.x);
    if (e < -0.04) discard;
    float side = eye.z < 0.0 ? -1.0 : 1.0;
    vec3 d = v_on - eye;
    vec2 p = v_on.xy + d.xy / max(0.05, abs(d.z)) * 2.4;                        // (that far behind it)
    vec2 q = vec2(0.5 + side * p.x / 5.6, 0.5 + (p.y - 1.45) / 3.5);
    q += 0.004 * vec2(sin(q.y * 9.0 + time * 0.7), cos(q.x * 8.0 - time * 0.6));
    vec3 c;
    if (has > 0.5) {
        c = texture(picture, abs(mod(q + 1.0, 2.0) - 1.0)).rgb * 1.1;
    } else {
        float a = cloud(q * 3.6 + vec2(time * 0.03, -time * 0.05)), b = cloud(q * 7.0 + a * 2.2 - time * 0.04);
        c = mix(tint * 0.10, tint, smoothstep(0.25, 0.75, a)) + colour * pow(b, 3.0) * 2.0;
    }
    // and the veil over it: ripples, brighter at its edge and where somebody comes near
    e = max(e, 0.0);
    float n = cloud(v_on.xy * 3.0 + vec2(sin(time * 0.31) * 2.0, -time * 0.35));
    float line = pow(1.0 - abs(2.0 * fract(n * 3.0 + time * 0.08) - 1.0), 7.0), edge = exp(-e * 9.0);
    float a = clamp(edge * 0.80 + exp(-v_on.y * 5.0) * 0.24 + line * (0.10 + 0.20 * near) + 0.04 + 0.06 * near,
                    0.0, 0.92);
    frag = vec4(mix(c, mix(colour, vec3(1.0), line * 0.4 + edge * 0.35) * (0.8 + 0.5 * near), a), 1.0);
    frag.rgb = mix(frag.rgb, fog.rgb, fog.a);
}
""",
    "sign": """
void main() {
    vec4 t = texture(picture, v_uv);                                            // (gold on a board of dark oak)
    vec2 e = min(v_uv, 1.0 - v_uv) * vec2(5.8, 1.0);
    vec3 c = vec3(0.17, 0.09, 0.05) * (0.7 + 0.6 * noise(v_uv * vec2(9.0, 40.0))) * (min(e.x, e.y) < 0.09 ? 1.7 : 1.0);
    c = mix(c * min(vec3(1.0), sky + sunlight * 0.5 + 0.25), t.rgb * colour, t.a);
    frag = vec4(mix(c, fog.rgb, fog.a), 1.0);
}
"""
}


def from_hub():
    """Whether this program's a world that was opened from the hub."""
    return bool(os.environ.get(HUB))


def leave(view, save=None):
    """Ends the program, for the hub to take over again: save() first, if there's anything to keep."""
    s = vr.stage(view)
    if save is not None and (s is None or s.leaving is None):
        save()
    if s is not None:
        s.quit()                                         # (it saves, if it's been told how)
    else:                                                # (once the frame's done: as if its window were closed)
        view.master.after(1, getattr(view.master, "_close_requested", view.master.destroy))


def land(view, where, who=None, save=None, by=None):
    """leave(), but you come back somewhere else in the hub than you went from: before the arch in its fun hall that goes
    to the playrooms ("fun"), the one to the poolrooms ("pools"), or the one to your home ("home"). by: "arch", if that's
    how, and not down a slide. who: who you are there from now on, as the hub's mirror has it ({"people", "parts",
    "role", "looks"}), till you're yourself again before that mirror."""
    path = os.environ.get(LAND)
    if path:
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"where": where, "who": who, "by": by}, f)
        except OSError:                                  # (where you went from, then)
            pass
    leave(view, save)


def clear(push_out, high=0.0, radius=0.35):
    """The floor(p) for Way.at() of a game that has push_out(p, radius), which moves a place out of whatever's solid:
    high (or high(p), if it's a function), where nothing would be moved."""
    def floor(p):
        q = np.asarray(push_out(np.array(p, float), radius), float)
        if math.hypot(q[0] - p[0], q[2] - p[2]) > 0.01:
            return None
        return float(high(p) if callable(high) else high)
    return floor


@contextlib.contextmanager
def amid():
    """with amid(): draws with one's own shaders, over what's there, amid another renderer's things: what was in use on
    the GPU is again, after it."""
    from andopy_gui.gl import gles as g
    was = [int(g.glGetIntegerv(k)) for k in (g.GL_CURRENT_PROGRAM, g.GL_VERTEX_ARRAY_BINDING, g.GL_ACTIVE_TEXTURE)]
    flags = [(k, bool(g.glIsEnabled(k))) for k in (g.GL_CULL_FACE, g.GL_BLEND, g.GL_DEPTH_TEST)]
    mask = bool(g.glGetIntegerv(g.GL_DEPTH_WRITEMASK))
    g.glEnable(g.GL_DEPTH_TEST)
    g.glDisable(g.GL_CULL_FACE)
    g.glDisable(g.GL_BLEND)
    g.glDepthMask(True)
    g.glActiveTexture(g.GL_TEXTURE0)
    had = int(g.glGetIntegerv(g.GL_TEXTURE_BINDING_2D))
    try:
        yield
    finally:
        g.glActiveTexture(g.GL_TEXTURE0)
        g.glBindTexture(g.GL_TEXTURE_2D, had)
        g.glDepthMask(mask)
        for k, on in flags:
            (g.glEnable if on else g.glDisable)(k)
        g.glUseProgram(was[0])
        g.glBindVertexArray(was[1])
        g.glActiveTexture(was[2])


class Way:
    """See the module's doc. matrix: where it stands (its +z comes out of it), or None while it's nowhere; gone:
    whether you've been through it."""

    def __init__(self, view, save=None):
        self.view, self.save = view, save
        self.on, self.drawn = from_hub() and not _platform.on_android(), False
        self.reset()

    def reset(self):
        """It's nowhere, till at()."""
        self.matrix, self.gone, self._before = None, False, 0.0
        self._was, self._pos, self._head = None, np.zeros(3), np.zeros(3)

    def at(self, pos, ahead=(0.0, 0.0, 1.0), floor=None, aside=False):
        """You begin at pos (your feet), looking ahead: it stands behind you, or wherever near there's room. aside:
        to one side, rather, out of the way of a camera that follows you."""
        self.reset()
        if not self.on:
            return
        p, a = np.array(pos, float), math.atan2(float(ahead[0]), float(ahead[2]))
        turns, offs = (ASIDE, ASIDE_OFF) if aside else (TURNS, OFF)
        ways = [a + math.radians(t) for t in turns]
        for spots, far in ((_WIDE, offs), (_TIGHT, (*offs, *FARTHER))):  # (in a passage its stones are in the walls)
            for off in far:
                for w in ways:
                    q = p + np.array((math.sin(w), 0.0, math.cos(w))) * off
                    y = self._room(p, q, w, floor, spots)
                    if y is not None:
                        return self.stand((q[0], y, q[2]), math.degrees(w) + 180.0)
        for least in (1.3, 0.5):                         # no room to walk through one: it's on a wall, then
            for w in ways:
                step, far = np.array((math.sin(w), 0.0, math.cos(w))) * 0.1, 0
                while far < 60 and (y := floor(p + step * (far + 1))) is not None and abs(float(y) - p[1]) < 0.75:
                    far += 1
                if least * 10 <= far < 60:
                    q = p + step * far
                    return self.stand((q[0], float(p[1]), q[2]), math.degrees(w) + 180.0, 0.35)
        w = ways[0]
        self.stand(p + np.array((math.sin(w), 0.0, math.cos(w))) * offs[0], math.degrees(w) + 180.0)

    def stand(self, at, yaw, before=0.0):
        """It stands just there: the middle of its sill, and the way it faces (degrees: 0 is +z). before: how far
        before it you're through already: for one on a wall."""
        c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        self.matrix = np.array(((c, 0, s, at[0]), (0, 1, 0, at[1]), (-s, 0, c, at[2]), (0, 0, 0, 1)), float)
        self._was, self._before = None, before

    @staticmethod
    def _room(p, q, w, floor, spots):
        """How high the floor is at q, if there's room there for the portal, and a way to it from p; or None."""
        if floor is None:
            return float(p[1])
        side, back = np.array((math.cos(w), 0.0, -math.sin(w))), np.array((math.sin(w), 0.0, math.cos(w)))
        n = max(5, int(np.linalg.norm(q - p) / 0.4))
        far = float(np.linalg.norm(q - p))
        for k in range(1, n):                            # (and the way there: but you do stand where you begin)
            y = floor(p + (q - p) * k / n)
            if y is None and far * k / n < 1.0:
                continue
            if y is None or abs(float(y) - p[1]) > 0.55:
                return None
        high = []
        for x, z in spots:
            y = floor(q + side * x + back * z)
            if y is None or abs(float(y) - p[1]) > 0.75:
                return None
            high.append(float(y))
        return min(high) if max(high) - min(high) < 0.5 else None

    def step(self, pos, ahead=None):
        """Your feet are here now. ahead: the way you look, or walk: through it backwards, in a fight, say, doesn't
        count. Whether you've just gone through; then the program's over once this frame is."""
        if self.matrix is None or self.gone or not self.drawn:       # (nobody walks out by what can't be seen)
            return False
        self._pos = np.array(pos, float)
        p = self._pos + self._head
        was, self._was = self._was, p
        if was is None or float(np.linalg.norm(p - was)) > 1.0:      # (carried off somewhere, not walked)
            return False
        inv = np.linalg.inv(self.matrix)
        a, b = (inv @ (*q, 1.0) for q in (was, p))
        a[2], b[2] = a[2] - self._before, b[2] - self._before
        if (a[2] > 0.0) == (b[2] > 0.0) or abs(b[0]) > 0.72 or not -0.8 < b[1] < 1.6:
            return False
        if ahead is not None and float(np.dot((p - was)[[0, 2]], np.asarray(ahead, float)[[0, 2]])) < 0.0:
            return False
        self.gone = True
        leave(self.view, self.save)
        return True

    # ------------------------------------------------------------------ how it looks
    def draw(self, camera, frame, lights=None, turn=None, first=True, fog=None):
        """camera: a scene.Camera, and frame, or a pair of matrices, view and projection. lights: procgen's (what its
        renderer has), or how light it is, 0 to 1. turn: a matrix from its axes to the picture's, if they differ.
        first: whether the camera's the player's own eyes. fog: (colour, near, far), if it isn't what lights say. What
        was in use on the GPU is again, after it: it can be called amid another renderer's things."""
        if self.matrix is None:
            return
        self.drawn = True
        if isinstance(camera, (tuple, list)):
            view, proj = camera
        else:
            view, proj = camera.view_matrix(), camera.projection_matrix(frame.aspect)
        m = self.matrix if turn is None else np.asarray(turn, float) @ self.matrix
        eye = (np.linalg.inv(np.asarray(view, float) @ m) @ (0, 0, 0, 1))[:3]        # (in its own axes)
        self._head = np.zeros(3)
        if first and scene.through is not None:          # (a step across your own room counts as well)
            d = (self.matrix @ (*eye, 1.0))[:3] - self._pos
            d[1] = 0.0
            if np.linalg.norm(d) < 2.0:
                self._head = d
        if np.linalg.norm(eye) > FAR:
            return
        stood = np.linalg.inv(self.matrix) @ (*self._pos, 1.0)
        near = max(0.0, min(1.0, (NEAR - float(np.linalg.norm(stood[[0, 2]]))) / (NEAR - 1.2)))
        art = getattr(self.view, "_wayback", None)
        if art is None:
            art = self.view._wayback = _Art()
        if fog is None and hasattr(lights, "fog"):
            fog = lights.fog, lights.fog_near, lights.fog_far
        thick = 0.0
        if fog is not None and fog[2] > 0:
            thick = max(0.0, min(1.0, (float(np.linalg.norm(eye)) - fog[1]) / max(1e-3, fog[2] - fog[1])))
        if thick < 1.0:
            art.draw(view, proj, m, eye, near, lights, getattr(frame, "time", 0.0),
                     (*map(float, fog[0]), thick) if fog is not None else (0.0, 0.0, 0.0, 0.0))


class _Art:
    """Its arch, and all that's in it, on the GPU."""

    def __init__(self, title=TITLE, path=None):
        from procibattle import pngio

        from andopy_gui.hub import house as H
        from andopy_gui.hub.place import lettered, quad
        self.size = H.PORTAL
        self.shaders = {k: scene.Shader(_VS, _FS + v) for k, v in _PARTS.items()}
        a = H.portal_frame(lamps=False).arrays()
        self.stone = scene.Mesh(a["pos"], a["nor"], None, None, np.asarray(a["idx"]).reshape(-1))
        self.opening = quad(H.PORTAL[0] + 0.1, H.PORTAL[1] + 0.05)
        self.sign = quad(H.SIGN[0], H.SIGN[1], H.PORTAL[1] + 0.40)
        self.title = scene.Texture(lettered(title, 672, 115), repeat=False)
        self.picture, path = None, path or os.environ.get(PICTURE)
        if path:
            try:
                self.picture = scene.Texture(np.ascontiguousarray(pngio.read_png(path)), repeat=False)
            except (OSError, ValueError):                # (clouds, then)
                pass

    def draw(self, view, proj, m, eye, near, lights, time, fog=(0.0, 0.0, 0.0, 0.0), colour=COLOUR, tint=TINT):
        sun, sunlight, sky = (0.3, 0.9, 0.3), 0.0, 0.8 if lights is None else lights
        if hasattr(lights, "ambient"):
            sun, sunlight, sky = -np.asarray(lights.sun_dir, float), lights.sun, np.asarray(lights.ambient) * 1.2
        sun = np.asarray(m, float)[:3, :3].T @ np.asarray(sun, float)
        say = dict(view=np.asarray(view, np.float32), projection=np.asarray(proj, np.float32), W=self.size[0],
                   T=self.size[1], eye=tuple(map(float, eye)), sun=tuple(sun / max(1e-6, np.linalg.norm(sun))),
                   sky=tuple(map(float, np.broadcast_to(sky, 3))), near=float(near), time=float(time) % 3600.0,
                   sunlight=tuple(map(float, np.broadcast_to(sunlight, 3))), colour=colour, tint=tint, picture=0,
                   fog=fog)
        with amid():
            self._part("stone", self.stone, m, say)
            self._part("beyond", self.opening, m, say, self.picture)
            c = 1.0 if eye[2] >= 0.0 else -1.0           # (it's read from either side)
            self._part("sign", self.sign, m @ np.diag((c, 1.0, c, 1.0)), say, self.title)

    def _part(self, kind, mesh, m, say, texture=None):
        from andopy_gui.gl import gles as g
        s = self.shaders[kind].use()
        s.set("model", np.asarray(m, np.float32))
        s.set("has", 1.0 if texture is not None else 0.0)
        for k, v in say.items():
            s.set(k, v)
        g.glBindTexture(g.GL_TEXTURE_2D, texture.id if texture is not None else 0)
        mesh.draw()
